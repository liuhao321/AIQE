"""提示词中心自检脚本（不依赖 pytest、不连共享 MySQL）

跑法（在 backend/ 目录下）：
    python scripts/verify_prompt_center.py

做法：
- 在**本地临时 SQLite 文件**上建 `prompts` / `users` 两张表
- 用 `app.dependency_overrides[get_db]` 把依赖切到 SQLite
- 用 `app.core.security.create_access_token` 签真 JWT（顺带验证鉴权链路）
- 通过 HTTP 接口跑一遍完整流程：新增 → 列表 → 编辑 → 删除

为什么不直接跑 pytest：`tests/conftest.py` 的 autouse fixture 会清空共享库的
users / projects / models / prompts 等表再还原，属于**共享库写操作**，交给人执行。
本脚本全程只碰本地临时文件，跑完自动删除。

> 注意：TestClient **不要**用 `with` 进入上下文 —— 那会触发 app 的 lifespan，
> 进而调用 ensure_schema() 去共享 MySQL 建表。这里刻意只实例化不发 lifespan。
"""
import os
import sys
import tempfile

# 保证能 import 到 app 包（脚本在 backend/scripts/ 下）
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient          # noqa: E402
from sqlalchemy import create_engine, text          # noqa: E402
from sqlalchemy.orm import sessionmaker             # noqa: E402

from app.core.security import create_access_token   # noqa: E402
from app.db.session import get_db                   # noqa: E402
from app.main import app                            # noqa: E402

BASE = "/api/prompts"

# 故意写「长提示词 + 换行」，用来验证摘要与正文都正确
CONTENT = """你是一个接口测试助手。
请根据以下接口文档生成测试用例：
1. 正常请求
2. 边界值
3. 异常场景"""


def _build_sqlite(path: str):
    """建一个只含 prompts / users 两张表的 SQLite 库"""
    engine = create_engine(f"sqlite:///{path}", future=True)
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS prompts (
                id         VARCHAR(32)  PRIMARY KEY,
                name       VARCHAR(100) NOT NULL,
                content    TEXT         NOT NULL,
                created_at BIGINT       NOT NULL,
                updated_at BIGINT       NOT NULL
            )
        """))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS users (
                id            VARCHAR(32)  PRIMARY KEY,
                username      VARCHAR(20)  NOT NULL,
                password_hash VARCHAR(255) NOT NULL,
                name          VARCHAR(20)  NOT NULL,
                phone         VARCHAR(11)  DEFAULT '',
                role          VARCHAR(20)  NOT NULL DEFAULT '普通用户',
                status        VARCHAR(10)  NOT NULL DEFAULT 'enabled',
                created_at    BIGINT       NOT NULL
            )
        """))
        conn.execute(text(
            "INSERT INTO users (id, username, password_hash, name, phone, role, status, created_at) "
            "VALUES ('u001', 'admin', 'x', '超级管理员', '', '超级管理员', 'enabled', 0)"
        ))
    return engine


def _check(label: str, cond: bool, detail: str = "") -> bool:
    mark = "PASS" if cond else "FAIL"
    print(f"  [{mark}] {label}" + (f" —— {detail}" if detail else ""))
    return cond


def main() -> int:
    # Windows 控制台默认 GBK，强制 UTF-8 输出（否则中文/emoji 会抛 UnicodeEncodeError）
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    tmp_dir = tempfile.mkdtemp(prefix="aiqe_prompt_check_")
    db_path = os.path.join(tmp_dir, "prompt_check.sqlite3")

    engine = _build_sqlite(db_path)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)

    def _get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_db

    token = create_access_token({"sub": "u001"})
    headers = {"Authorization": f"Bearer {token}"}

    passed = True
    # 不用 with —— 避免触发 lifespan（那会去共享 MySQL 建表）
    client = TestClient(app)

    print("\n== 提示词中心自检 ==")

    # --- 0. 未登录访问 ---
    r = client.get(BASE)
    passed &= _check("未登录访问列表返回 401", r.status_code == 401, f"status={r.status_code}")

    # --- 1. 列表为空 ---
    r = client.get(BASE, headers=headers)
    body = r.json()
    passed &= _check("初始列表为空", body["ok"] is True and body["data"] == [], str(body))

    # --- 2. 新增「接口执行」提示词 ---
    r = client.post(BASE, json={"name": "接口执行", "content": CONTENT}, headers=headers)
    body = r.json()
    created = body.get("data") or {}
    passed &= _check(
        "新增提示词「接口执行」成功",
        body["ok"] is True and created.get("name") == "接口执行" and bool(created.get("id")),
        f"id={created.get('id')}",
    )
    passed &= _check(
        "返回的正文与录入一致",
        created.get("content") == CONTENT,
        "",
    )
    passed &= _check(
        "内容摘要为单行折叠",
        created.get("contentSummary") == " ".join(CONTENT.split()),
        repr(created.get("contentSummary")),
    )
    prompt_id = created.get("id")

    # --- 3. 列表能看到 ---
    r = client.get(BASE, headers=headers)
    items = r.json()["data"]
    passed &= _check(
        "列表里能看到刚新增的提示词",
        len(items) == 1 and items[0]["id"] == prompt_id and items[0]["name"] == "接口执行",
        f"共 {len(items)} 条",
    )

    # --- 4. 重名冲突 ---
    r = client.post(BASE, json={"name": "接口执行", "content": "重复"}, headers=headers)
    passed &= _check(
        "同名提示词重复新增被拒",
        r.json()["ok"] is False and "已存在" in r.json()["message"],
        r.json()["message"],
    )

    # --- 5. 必填校验 ---
    r = client.post(BASE, json={"name": "", "content": "x"}, headers=headers)
    passed &= _check("名称为空被拒", r.json()["ok"] is False, r.json()["message"])
    r = client.post(BASE, json={"name": "x", "content": "   "}, headers=headers)
    passed &= _check("内容为空白被拒", r.json()["ok"] is False, r.json()["message"])

    # --- 6. 编辑 ---
    r = client.put(
        f"{BASE}/{prompt_id}",
        json={"name": "接口执行 V2", "content": "改过的提示词内容"},
        headers=headers,
    )
    body = r.json()
    data = body.get("data") or {}
    passed &= _check(
        "编辑成功（名称 + 内容）",
        body["ok"] is True and data.get("name") == "接口执行 V2"
        and data.get("content") == "改过的提示词内容",
        str(data),
    )

    r = client.get(BASE, headers=headers)
    items = r.json()["data"]
    passed &= _check(
        "列表里看到编辑后的内容",
        len(items) == 1 and items[0]["name"] == "接口执行 V2"
        and items[0]["content"] == "改过的提示词内容",
        "",
    )

    # --- 7. 删除 ---
    r = client.delete(f"{BASE}/{prompt_id}", headers=headers)
    passed &= _check("删除成功", r.json()["ok"] is True, r.json()["message"])

    r = client.get(BASE, headers=headers)
    passed &= _check("删除后列表为空", r.json()["data"] == [], "")

    # --- 8. 删除不存在的提示词 ---
    r = client.delete(f"{BASE}/not-exist", headers=headers)
    passed &= _check("删除不存在的提示词返回 404", r.status_code == 404, f"status={r.status_code}")

    app.dependency_overrides.pop(get_db, None)
    client.close()
    engine.dispose()

    # 清理临时文件
    try:
        os.remove(db_path)
        os.rmdir(tmp_dir)
    except OSError:
        pass

    print("\n== 结果 ==")
    print("全部通过 (ALL PASSED)" if passed else "存在失败项 (HAS FAILURES)")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
