"""Tests require a dedicated disposable MySQL instance."""
import os
import secrets
import tempfile

os.environ.update(
    JWT_SECRET=secrets.token_urlsafe(48),
    DB_NAME=f"aiqe_project_test_{os.getpid()}",
    ALLOW_REGISTRATION="true",
    REDIS_URL="", RABBITMQ_URL="", MINIO_ACCESS_KEY="", MINIO_SECRET_KEY="",
    AI_MODEL_API_KEY="",
)
os.environ["WORKSPACE_ROOT"] = os.path.join(
    tempfile.gettempdir(), f"aiqe_test_workspace_{os.getpid()}"
)

# 对象存储也要隔离：测试不该把产物传到真实 bucket
os.environ["MINIO_BUCKET"] = f"aiqe_artifacts_test_{os.getpid()}"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db.ensure_schema import ensure_schema  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402

# 表结构兜底：**必须在备份之前**把表 / 列对齐到最新版本
# （比如 agent_configs 的 model → model_id、mcp → mcp_clients 改列）
# 否则备份到的是旧列名，测试结束后还原会失败（甚至把表清空却还原不回来）。
ensure_schema()

# 测试期间会被清空 + 还原的表
MANAGED_TABLES = (
    "users",
    "projects",
    "project_members", "project_preferences", "project_documents", "workspace_versions", "studio_runs", "studio_events",
    "chat_sessions",
    "models",
    "prompts",
    "agent_configs",
    "agent_sessions",
)


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def _existing_tables() -> set[str]:
    """库里已存在的表名（表还没建时不算错，直接跳过）"""
    db = SessionLocal()
    try:
        return {r[0] for r in db.execute(text("SHOW TABLES")).fetchall()}
    finally:
        db.close()


def _backup_table(table: str) -> list[dict]:
    db = SessionLocal()
    try:
        rows = db.execute(text(f"SELECT * FROM {table}")).fetchall()
        return [dict(r._mapping) for r in rows]
    finally:
        db.close()


def _truncate_all(existing: set[str]) -> None:
    db = SessionLocal()
    try:
        for table in MANAGED_TABLES:
            if table in existing:
                db.execute(text(f"DELETE FROM {table}"))
        db.commit()
    finally:
        db.close()


def _restore_table(table: str, rows: list[dict]) -> None:
    if not rows:
        return
    db = SessionLocal()
    try:
        cols = list(rows[0].keys())
        # 只还原**当前表里还在的列**（表结构在测试期间被改过时，旧列名会写不进去）
        existing = {r[0] for r in db.execute(text("SHOW COLUMNS FROM " + table)).fetchall()}
        cols = [c for c in cols if c in existing]
        if not cols:
            return
        placeholders = ", ".join(f":{c}" for c in cols)
        col_list = ", ".join(cols)
        for row in rows:
            db.execute(
                text(f"INSERT INTO {table} ({col_list}) VALUES ({placeholders})"),
                {c: row.get(c) for c in cols},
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


@pytest.fixture(scope="session", autouse=True)
def _cleanup_test_minio_bucket():
    """测试结束后删掉本进程用的测试 bucket（别在 MinIO 上留垃圾）"""
    yield
    bucket = os.environ.get("MINIO_BUCKET", "")
    if not bucket.startswith("aiqe_artifacts_test_"):
        return
    try:
        from minio import Minio
        from app.config import settings

        client = Minio(
            settings.MINIO_ENDPOINT,
            access_key=settings.MINIO_ACCESS_KEY,
            secret_key=settings.MINIO_SECRET_KEY,
            secure=settings.MINIO_SECURE,
        )
        if client.bucket_exists(bucket):
            for obj in client.list_objects(bucket, recursive=True):
                client.remove_object(bucket, obj.object_name)
            client.remove_bucket(bucket)
    except Exception:  # noqa: BLE001 - 清理失败不影响测试结果
        pass


@pytest.fixture(autouse=True)
def isolate_and_restore_data(tmp_path, monkeypatch):
    """每个测试：备份 → 清表 + seed admin → 跑测试 → 清表 → 还原

    效果：测试之间完全隔离；用户数据在 pytest 跑完后原样保留。
    """
    from app.config import settings
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(tmp_path))
    existing = _existing_tables()

    users_backup = _backup_table("users") if "users" in existing else []
    projects_backup = _backup_table("projects") if "projects" in existing else []
    sessions_backup = _backup_table("chat_sessions") if "chat_sessions" in existing else []
    models_backup = _backup_table("models") if "models" in existing else []
    prompts_backup = _backup_table("prompts") if "prompts" in existing else []
    agents_backup = _backup_table("agent_configs") if "agent_configs" in existing else []
    agent_sessions_backup = (
        _backup_table("agent_sessions") if "agent_sessions" in existing else []
    )

    # 测试前：清表 + seed admin
    _truncate_all(existing)
    _seed_admin()
    yield
    # 测试后：清表 → 还原用户原始数据
    _truncate_all(existing)
    _restore_table("users", users_backup)
    _restore_table("projects", projects_backup)
    _restore_table("chat_sessions", sessions_backup)
    _restore_table("models", models_backup)
    _restore_table("prompts", prompts_backup)
    _restore_table("agent_configs", agents_backup)
    _restore_table("agent_sessions", agent_sessions_backup)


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
