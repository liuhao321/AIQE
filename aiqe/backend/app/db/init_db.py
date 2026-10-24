"""数据库初始化脚本：执行 init_db.sql + 插入测试数据

使用方式：python -m app.db.init_db
"""
import os
import time
from pathlib import Path

import pymysql
from sqlalchemy import text

from app.config import settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import SessionLocal, engine


# 与 Part2 前端 mock 数据完全一致
SEED_USERS = [
    {"id": "u001", "username": "admin",   "name": "超级管理员", "phone": "13800000001", "role": "超级管理员", "status": "enabled", "days_ago": 30},
    {"id": "u002", "username": "tester1", "name": "张三",       "phone": "13800000002", "role": "测试工程师", "status": "enabled", "days_ago": 20},
    {"id": "u003", "username": "tester2", "name": "李四",       "phone": "13800000003", "role": "测试工程师", "status": "enabled", "days_ago": 18},
    {"id": "u004", "username": "dev1",    "name": "王五",       "phone": "13800000004", "role": "开发工程师", "status": "enabled", "days_ago": 15},
    {"id": "u005", "username": "viewer1", "name": "赵六",       "phone": "13800000005", "role": "只读用户",   "status": "enabled", "days_ago": 10},
    {"id": "u006", "username": "tester3", "name": "钱七",       "phone": "13800000006", "role": "测试工程师", "status": "disabled","days_ago": 5},
]

PLAIN_PASSWORD = "123456"

# 项目种子数据（演示用）
SEED_PROJECTS = [
    {"id": "pj001", "name": "默认项目",  "description": "系统默认项目，未指定时使用", "workspace_path": "workspace\\default",     "is_default": 1},
    {"id": "pj002", "name": "电商平台测试", "description": "AIQE 平台自身的端到端测试项目", "workspace_path": "workspace\\e2e",   "is_default": 0},
    {"id": "pj003", "name": "API 自动化",   "description": "接口层自动化测试集合",       "workspace_path": "workspace\\api-test",  "is_default": 0},
]


def execute_sql_file(path: str) -> None:
    """读取 SQL 文件并按语句执行（按 ';' 切分）"""
    sql = Path(path).read_text(encoding="utf-8")
    # 去掉注释行
    statements = []
    for raw in sql.split(";"):
        line = "\n".join(
            l for l in raw.splitlines()
            if l.strip() and not l.strip().startswith("--")
        ).strip()
        if line:
            statements.append(line)

    # 用 pymysql 直接连（不依赖 SQLAlchemy engine，因为 init_db.sql 含 CREATE DATABASE）
    conn = pymysql.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        user=settings.DB_USER,
        password=settings.DB_PASSWORD,
        connect_timeout=10,
    )
    try:
        with conn.cursor() as cur:
            for stmt in statements:
                cur.execute(stmt)
        conn.commit()
        print(f"[init_db] SQL file executed: {path}")
    finally:
        conn.close()


def create_tables_via_sqlalchemy() -> None:
    """用 SQLAlchemy 在指定 DB 上建表（依赖 DATABASE_URL 已包含 dbname）"""
    Base.metadata.create_all(bind=engine)
    print(f"[init_db] Tables created via SQLAlchemy: {list(Base.metadata.tables.keys())}")


def seed_users() -> None:
    """插入 6 个测试用户（密码 123456）"""
    db = SessionLocal()
    try:
        # 清空旧数据（幂等）
        db.execute(text("DELETE FROM users"))
        db.commit()

        pwd_hash = hash_password(PLAIN_PASSWORD)
        now_ms = int(time.time() * 1000)
        ms_per_day = 24 * 60 * 60 * 1000

        for u in SEED_USERS:
            db.execute(
                text("""
                    INSERT INTO users (id, username, password_hash, name, phone, role, status, created_at)
                    VALUES (:id, :username, :pwd_hash, :name, :phone, :role, :status, :created_at)
                """),
                {
                    "id": u["id"],
                    "username": u["username"],
                    "pwd_hash": pwd_hash,
                    "name": u["name"],
                    "phone": u["phone"],
                    "role": u["role"],
                    "status": u["status"],
                    "created_at": now_ms - u["days_ago"] * ms_per_day,
                },
            )
        db.commit()
        print(f"[init_db] Seeded {len(SEED_USERS)} users (password: {PLAIN_PASSWORD})")
    finally:
        db.close()


def seed_projects() -> None:
    """插入项目种子数据"""
    db = SessionLocal()
    try:
        db.execute(text("DELETE FROM projects"))
        db.commit()

        now_ms = int(time.time() * 1000)
        ms_per_day = 24 * 60 * 60 * 1000
        for idx, p in enumerate(SEED_PROJECTS):
            db.execute(
                text("""
                    INSERT INTO projects
                        (id, name, description, workspace_path, is_active, is_default, is_deleted, created_at, updated_at)
                    VALUES
                        (:id, :n, :d, :w, 1, :df, 0, :ts, :ts)
                """),
                {
                    "id": p["id"],
                    "n": p["name"],
                    "d": p.get("description") or "",
                    "w": p.get("workspace_path") or "",
                    "df": p["is_default"],
                    "ts": now_ms - idx * ms_per_day,
                },
            )
        db.commit()
        print(f"[init_db] Seeded {len(SEED_PROJECTS)} projects")
    finally:
        db.close()


def main() -> None:
    here = Path(__file__).resolve().parent.parent.parent  # Part2/backend/
    sql_path = here / "init_db.sql"
    if not sql_path.exists():
        raise FileNotFoundError(f"init_db.sql not found at {sql_path}")

    print(f"== Initializing DB: {settings.DB_NAME} @ {settings.DB_HOST}:{settings.DB_PORT} ==")
    execute_sql_file(str(sql_path))
    create_tables_via_sqlalchemy()
    seed_users()
    seed_projects()
    print("== Init done ==")


if __name__ == "__main__":
    main()
