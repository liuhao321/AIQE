"""确保数据库表结构存在且是最新版本（幂等、只建表 / 改列，不动业务数据）

## 为什么单独做这个

`init_db.sql` 是表结构的唯一定义，但 `python -m app.db.init_db` 在跑完 DDL 之后
会 **清空 users / projects 再重灌种子数据** —— 在共享库里跑它会冲掉用户数据
（所以不能拿它当「补建缺失表 / 补齐缺失列」的手段）。

这里提供一个「只建表 + 只改列」的入口：应用启动时调用一次，
- 缺哪张表 → `CREATE TABLE IF NOT EXISTS` 补建
- 缺哪列 / 列名过时 → `ALTER TABLE` 补齐（**保留已有数据**）

已有数据一律不动。

## 安全约束

- 建表只执行 `CREATE TABLE` 开头的语句
- `CREATE DATABASE` / `USE` / `DELETE` / `DROP` 一律跳过
- 已经存在的表 / 列直接跳过，不执行 DDL
- 建表 / 改列失败只记日志、不抛异常（数据库不可用时不应该让整个应用起不来）
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

import pymysql

from app.config import settings

logger = logging.getLogger(__name__)

# init_db.sql 位于 backend/ 根目录（app/db/ensure_schema.py → 上两级）
_SQL_PATH = Path(__file__).resolve().parents[2] / "init_db.sql"

# 从 DDL 里抠出表名（用于判断表是否已存在）
_TABLE_RE = re.compile(r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+(\w+)", re.IGNORECASE)

# 表 → 旧列名 → (新列名, 新列定义)
# 用 CHANGE COLUMN 改名：MySQL / MariaDB 都支持，且**保留原有数据**
_COLUMN_RENAMES: dict[str, dict[str, tuple[str, str]]] = {
    "agent_configs": {
        # 绑定模型：model → model_id（对齐「选择 skills / mcp 后回写」的字段格式）
        "model": ("model_id", "VARCHAR(100) NOT NULL DEFAULT ''"),
        # 绑定的 MCP 列表：mcp → mcp_clients
        "mcp": ("mcp_clients", "LONGTEXT NOT NULL"),
    },
}

# 表 → 必须存在的列（列名 → 列定义）
_REQUIRED_COLUMNS: dict[str, dict[str, str]] = {
    "prompts": {
        # 分类（需求 / 测试 / 自动化 / 数据与工具 ...）：前端按分类分组展示
        "category": "VARCHAR(50) NOT NULL DEFAULT ''",
    },
    "agent_configs": {
        "model_id": "VARCHAR(100) NOT NULL DEFAULT ''",
        "skills": "LONGTEXT NOT NULL",
        "mcp_clients": "LONGTEXT NOT NULL",
        # 绑定的任务提示词（提示词中心里的名称列表，JSON 数组字符串）
        "prompts": "LONGTEXT NOT NULL",
        "migration_pending": "TINYINT(1) NOT NULL DEFAULT 0",
        "engine_code": "VARCHAR(50) NOT NULL DEFAULT 'AgentScope'",
    },
}


def _ddl_statements(sql_text: str) -> list[str]:
    """从 SQL 文件里挑出 CREATE TABLE 语句（其它语句一律忽略）"""
    out: list[str] = []
    for raw in sql_text.split(";"):
        stmt = "\n".join(
            line
            for line in raw.splitlines()
            if line.strip() and not line.strip().startswith("--")
        ).strip()
        if stmt and stmt.upper().startswith("CREATE TABLE"):
            out.append(stmt)
    return out


def _existing_tables(cur) -> set[str]:
    cur.execute("SHOW TABLES")
    return {r[0] for r in cur.fetchall()}


def _existing_columns(cur, table: str) -> set[str]:
    cur.execute(
        "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s",
        (settings.DB_NAME, table),
    )
    return {r[0] for r in cur.fetchall()}


def _migrate_columns(cur) -> list[str]:
    """补齐 / 改名列（保留数据），返回变更说明"""
    changes: list[str] = []
    # 要处理的表 = 有改名规则的 + 只要求补列的（别漏掉后者）
    tables = list(_COLUMN_RENAMES.keys())
    for _t in _REQUIRED_COLUMNS:
        if _t not in tables:
            tables.append(_t)
    for table in tables:
        renames = _COLUMN_RENAMES.get(table, {})
        cols = _existing_columns(cur, table)
        if not cols:
            continue    # 表还没建 → 建表时会带上最新列定义

        for old, (new, ddl) in renames.items():
            if old in cols and new not in cols:
                # 旧列还在、新列没有 → 改名（CHANGE COLUMN 会保留数据）
                cur.execute(f"ALTER TABLE `{table}` CHANGE COLUMN `{old}` `{new}` {ddl}")
                cols.discard(old)
                cols.add(new)
                changes.append(f"{table}: `{old}` → `{new}`")
            elif old in cols and new in cols:
                # 两列都在（手工加过）→ 把旧列的数据补到新列
                cur.execute(
                    f"UPDATE `{table}` SET `{new}` = `{old}` WHERE `{new}` = '' AND `{old}` != ''"
                )
                changes.append(f"{table}: `{old}` 的数据已并入 `{new}`")

        for name, ddl in _REQUIRED_COLUMNS.get(table, {}).items():
            if name not in cols:
                cur.execute(f"ALTER TABLE `{table}` ADD COLUMN `{name}` {ddl}")
                cols.add(name)
                changes.append(f"{table}: 新增列 `{name}`")
    return changes


def ensure_schema() -> list[str]:
    """建表 + 补列（幂等）。返回本次的变更说明；失败只记日志、不抛异常"""
    if not _SQL_PATH.exists():
        logger.warning("[schema] 找不到 %s，跳过建表", _SQL_PATH)
        return []
    try:
        sql_text = _SQL_PATH.read_text(encoding="utf-8")
    except OSError as e:
        logger.warning("[schema] 读取 %s 失败：%s", _SQL_PATH, e)
        return []

    stmts = _ddl_statements(sql_text)
    # 库相关的语句**自己处理**：目标库是 settings.DB_NAME，
    # 不能照抄 init_db.sql 里写死的库名 —— 否则测试库场景会去动生产库。
    stmts = [
        s for s in stmts
        if not re.match(r"^\s*(USE|CREATE\s+DATABASE)\b", s, re.IGNORECASE)
    ]
    if not stmts:
        return []

    changes: list[str] = []
    try:
        # 用 pymysql 直连（和 app/db/init_db.py 同一套做法）：
        # DDL 不走 SQLAlchemy 事务，避免 MySQL 隐式提交和事务状态打架
        conn = pymysql.connect(
            host=settings.DB_HOST,
            port=settings.DB_PORT,
            user=settings.DB_USER,
            password=settings.DB_PASSWORD,
            charset="utf8mb4",
            connect_timeout=10,
        )
        try:
            with conn.cursor() as cur:
                # 目标库可能还不存在（测试库就是这种）→ 先建再切
                cur.execute(
                    f"CREATE DATABASE IF NOT EXISTS `{settings.DB_NAME}` "
                    "DEFAULT CHARACTER SET utf8mb4 DEFAULT COLLATE utf8mb4_unicode_ci"
                )
                cur.execute(f"USE `{settings.DB_NAME}`")
                existing = _existing_tables(cur)
                for stmt in stmts:
                    m = _TABLE_RE.search(stmt)
                    table = m.group(1) if m else ""
                    if table and table in existing:
                        continue          # 已有 → 跳过，不执行 DDL
                    cur.execute(stmt)
                    changes.append(f"新建表 `{table}`")
                # 表建好后再补列（改名列 / 加新列，保留数据）
                changes.extend(_migrate_columns(cur))
            conn.commit()
        finally:
            conn.close()
    except Exception as e:
        logger.warning("[schema] 建表 / 补列失败（应用继续运行）：%s", e)
        return []

    if changes:
        logger.info("[schema] 表结构已更新：%s", "；".join(changes))
    else:
        logger.info("[schema] 表结构完整，无需调整")
    return changes


def ensure_default_model_config() -> None:
    """修正历史种子中的 MiniMax 适配器配置，不覆盖用户自定义模型。"""
    try:
        conn = pymysql.connect(
            host=settings.DB_HOST, port=settings.DB_PORT, user=settings.DB_USER,
            password=settings.DB_PASSWORD, charset="utf8mb4", connect_timeout=10,
            database=settings.DB_NAME,
        )
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE models SET provider=%s, base_url=%s "
                    "WHERE is_default=1 AND model_code LIKE 'MiniMax%%'",
                    ("minimax", "https://api.minimaxi.com/anthropic"),
                )
            conn.commit()
        finally:
            conn.close()
    except Exception as e:
        logger.warning("[model] 默认 MiniMax 配置校正失败（应用继续运行）：%s", e)
