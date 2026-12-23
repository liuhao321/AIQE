"""项目（project）模块测试：CRUD + 默认项目保护 + 软删除 + 唯一性"""
import pytest
from sqlalchemy import text

from app.db.session import SessionLocal


# ---------- 列表 ----------
def test_list_projects_default_order(client, auth_header):
    """默认项目排第一（先插一个非默认 + 一个默认）"""
    db = SessionLocal()
    try:
        db.execute(text("DELETE FROM projects"))
        db.execute(text("INSERT INTO projects (id, name, is_active, is_default, is_deleted, created_at, updated_at) "
                        "VALUES ('p_normal', '普通项目', 1, 0, 0, 1000, 1000)"))
        db.execute(text("INSERT INTO projects (id, name, is_active, is_default, is_deleted, created_at, updated_at) "
                        "VALUES ('p_def', '默认项目', 1, 1, 0, 2000, 2000)"))
        db.commit()
    finally:
        db.close()
    r = client.get("/api/projects", headers=auth_header)
    items = r.json()["data"]
    assert len(items) == 2
    assert items[0]["id"] == "p_def"      # 默认排第一
    assert items[0]["isDefault"] is True


def test_list_projects_excludes_soft_deleted(client, auth_header):
    """软删除的项目不出现在列表"""
    # 直接通过 DB 插入项目并软删
    db = SessionLocal()
    try:
        db.execute(text("DELETE FROM projects"))
        db.execute(text("INSERT INTO projects (id, name, is_active, is_default, is_deleted, created_at, updated_at) "
                        "VALUES ('p1', '活跃项目', 1, 0, 0, 1000, 1000)"))
        db.execute(text("INSERT INTO projects (id, name, is_active, is_default, is_deleted, created_at, updated_at) "
                        "VALUES ('p2', '软删项目', 1, 0, 1, 1000, 1000)"))
        db.execute(text("INSERT INTO projects (id, name, is_active, is_default, is_deleted, created_at, updated_at) "
                        "VALUES ('p3', '禁用项目', 0, 0, 0, 1000, 1000)"))
        db.commit()
    finally:
        db.close()

    r = client.get("/api/projects", headers=auth_header)
    items = r.json()["data"]
    names = [p["name"] for p in items]
    assert "活跃项目" in names
    assert "软删项目" not in names     # 软删的不应出现
    assert "禁用项目" not in names     # 禁用的不应出现


# ---------- 新建 ----------
def test_create_project_success(client, auth_header):
    r = client.post("/api/projects", headers=auth_header, json={
        "name": "新项目A", "description": "测试"
    })
    assert r.json()["ok"] is True
    p = r.json()["data"]
    assert p["name"] == "新项目A"
    assert p["isActive"] is True
    assert p["isDefault"] is False
    assert p["id"].startswith("p")


def test_create_project_duplicate_name(client, auth_header):
    """同名重复 → 业务失败"""
    client.post("/api/projects", headers=auth_header, json={"name": "重名"})
    r = client.post("/api/projects", headers=auth_header, json={"name": "重名"})
    assert r.json()["ok"] is False
    assert "已存在" in r.json()["message"]


def test_create_project_empty_name(client, auth_header):
    """空名称 → 422 验证错误"""
    r = client.post("/api/projects", headers=auth_header, json={"name": ""})
    assert r.json()["ok"] is False


def test_create_project_default_workspace(client, auth_header):
    """不填 workspace_path → 自动用 workspace\\{name}"""
    r = client.post("/api/projects", headers=auth_header, json={"name": "AutoDir"})
    p = r.json()["data"]
    assert "AutoDir" in p["workspacePath"]   # 驼峰命名


# ---------- 详情 ----------
def test_get_project(client, auth_header):
    r1 = client.post("/api/projects", headers=auth_header, json={"name": "详情测试"})
    pid = r1.json()["data"]["id"]
    r2 = client.get(f"/api/projects/{pid}", headers=auth_header)
    assert r2.json()["ok"] is True
    assert r2.json()["data"]["name"] == "详情测试"


def test_get_project_not_found(client, auth_header):
    r = client.get("/api/projects/nonexist", headers=auth_header)
    assert r.json()["ok"] is False
    assert r.status_code == 404


# ---------- 更新 ----------
def test_update_project_success(client, auth_header):
    r1 = client.post("/api/projects", headers=auth_header, json={"name": "原名"})
    pid = r1.json()["data"]["id"]
    r2 = client.put(f"/api/projects/{pid}", headers=auth_header, json={
        "name": "新名", "description": "新描述", "is_active": False
    })
    assert r2.json()["ok"] is True
    p = r2.json()["data"]
    assert p["name"] == "新名"
    assert p["description"] == "新描述"
    assert p["isActive"] is False


def test_update_default_project_details(client, auth_header):
    """默认项目可改名，不能直接停用"""
    db = SessionLocal()
    try:
        db.execute(text("DELETE FROM projects"))
        db.execute(text("INSERT INTO projects (id, name, is_active, is_default, is_deleted, created_at, updated_at) "
                        "VALUES ('def', '默认项目', 1, 1, 0, 1000, 1000)"))
        db.commit()
    finally:
        db.close()
    result = client.put("/api/projects/def", headers=auth_header, json={"name": "新名称"}).json()
    assert result["ok"] and result["data"]["name"] == "新名称" and result["data"]["isDefault"]
    r = client.put("/api/projects/def", headers=auth_header, json={"is_active": False})
    assert r.json()["ok"] is False
    assert "默认项目" in r.json()["message"]


# ---------- 删除（软删除） ----------
def test_delete_project_soft(client, auth_header):
    r1 = client.post("/api/projects", headers=auth_header, json={"name": "待删除"})
    pid = r1.json()["data"]["id"]
    r2 = client.delete(f"/api/projects/{pid}", headers=auth_header)
    assert r2.json()["ok"] is True

    # 列表中不应再有
    r3 = client.get("/api/projects", headers=auth_header)
    assert all(p["id"] != pid for p in r3.json()["data"])

    # DB 中 is_deleted=1
    db = SessionLocal()
    try:
        row = db.execute(text("SELECT is_deleted FROM projects WHERE id = :i"), {"i": pid}).first()
        assert row._mapping["is_deleted"] == 1
    finally:
        db.close()


def test_delete_default_project_blocked(client, auth_header):
    """默认项目禁止删除"""
    db = SessionLocal()
    try:
        db.execute(text("DELETE FROM projects"))
        db.execute(text("INSERT INTO projects (id, name, is_active, is_default, is_deleted, created_at, updated_at) "
                        "VALUES ('def', '默认', 1, 1, 0, 1000, 1000)"))
        db.commit()
    finally:
        db.close()
    r = client.delete("/api/projects/def", headers=auth_header)
    assert r.json()["ok"] is False
    assert "默认" in r.json()["message"]


# ---------- 鉴权 ----------
def test_list_requires_token(client):
    r = client.get("/api/projects")
    assert r.json()["ok"] is False
    assert r.status_code == 401
