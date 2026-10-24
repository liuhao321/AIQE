"""pytest fixtures：client + 测试前后**备份并还原** users/projects 数据

重要（用户偏好）：不要因为跑 pytest 而清空用户已有的项目/用户数据。
本实现策略 = 测试隔离 + 数据零损失：

- 测试前：把当前 users / projects 表的所有行备份到内存
- 测试中：清表 + seed admin（保证测试隔离）
- 测试后：再清表 → 把备份的数据原样插回去

仅 seed admin 是密码 123456（hash 已生成，直接复用）。
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def _backup_table(table: str) -> list[dict]:
    db = SessionLocal()
    try:
        rows = db.execute(text(f"SELECT * FROM {table}")).fetchall()
        return [dict(r._mapping) for r in rows]
    finally:
        db.close()


def _truncate_all() -> None:
    db = SessionLocal()
    try:
        db.execute(text("DELETE FROM projects"))
        db.execute(text("DELETE FROM users"))
        db.commit()
    finally:
        db.close()


def _restore_table(table: str, rows: list[dict]) -> None:
    if not rows:
        return
    db = SessionLocal()
    try:
        cols = list(rows[0].keys())
        placeholders = ", ".join(f":{c}" for c in cols)
        col_list = ", ".join(cols)
        for row in rows:
            db.execute(
                text(f"INSERT INTO {table} ({col_list}) VALUES ({placeholders})"),
                row,
            )
        db.commit()
    finally:
        db.close()


def _seed_admin() -> None:
    """seed 一个 admin 账号（密码 123456）保证测试能登录"""
    db = SessionLocal()
    try:
        pwd_hash = hash_password("123456")
        db.execute(
            text("INSERT INTO users (id, username, password_hash, name, phone, role, status, created_at) "
                 "VALUES (:id, :u, :p, :n, :ph, :r, :s, :ts)"),
            {
                "id": "u001", "u": "admin", "p": pwd_hash,
                "n": "超级管理员", "ph": "13800000001",
                "r": "超级管理员", "s": "enabled", "ts": 1788852039363,
            },
        )
        db.commit()
    finally:
        db.close()


@pytest.fixture(autouse=True)
def isolate_and_restore_data():
    """每个测试：备份 → 清表 + seed admin → 跑测试 → 清表 → 还原

    效果：测试之间完全隔离；用户数据在 pytest 跑完后原样保留。
    """
    users_backup = _backup_table("users")
    projects_backup = _backup_table("projects")

    # 测试前：清表 + seed admin
    _truncate_all()
    _seed_admin()
    yield
    # 测试后：清表 → 还原用户原始数据
    _truncate_all()
    _restore_table("users", users_backup)
    _restore_table("projects", projects_backup)


@pytest.fixture
def admin_user():
    """种 admin + 通过 login 拿 token（避免自己造 JWT）"""
    with TestClient(app) as c:
        r = c.post("/api/auth/login", json={"username": "admin", "password": "123456"})
        return {
            "id": "u001",
            "username": "admin",
            "token": r.json()["data"]["token"],
        }


@pytest.fixture
def auth_header(admin_user):
    return {"Authorization": f"Bearer {admin_user['token']}"}
