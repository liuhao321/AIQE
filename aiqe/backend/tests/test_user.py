"""用户管理测试：列表 / CRUD / 重置密码 / 启停 / 角色"""
import pytest
from sqlalchemy import text

from app.core.security import hash_password
from app.db.session import SessionLocal


def _seed(db, u):
    """插一个用户"""
    db.execute(
        text("INSERT INTO users (id, username, password_hash, name, phone, role, status, created_at) "
             "VALUES (:id, :u, :p, :n, :ph, :r, :s, :ts)"),
        {**u, "p": hash_password("123456")},
    )
    db.commit()


def test_list_users(client, auth_header):
    """列表能拿到 admin（fixture 已种）"""
    r = client.get("/api/users", headers=auth_header)
    assert r.json()["ok"] is True
    data = r.json()["data"]
    assert data["total"] == 1
    assert data["rows"][0]["username"] == "admin"


def test_list_users_keyword(client, auth_header):
    """按关键字搜索"""
    db = SessionLocal()
    try:
        _seed(db, {"id": "u010", "u": "alice", "n": "爱丽丝", "ph": "13900000001",
                    "r": "测试工程师", "s": "enabled", "ts": 1000})
        _seed(db, {"id": "u011", "u": "bob",   "n": "鲍勃",     "ph": "13900000002",
                    "r": "开发工程师", "s": "enabled", "ts": 2000})
    finally:
        db.close()

    r = client.get("/api/users?keyword=alice", headers=auth_header)
    data = r.json()["data"]
    assert data["total"] == 1
    assert data["rows"][0]["username"] == "alice"

    r = client.get("/api/users?keyword=139", headers=auth_header)
    assert r.json()["data"]["total"] == 2  # phone match


def test_list_users_filter_role_status(client, auth_header):
    """按角色/状态筛选"""
    db = SessionLocal()
    try:
        _seed(db, {"id": "u020", "u": "t1", "n": "A", "ph": "1",
                    "r": "测试工程师", "s": "enabled",  "ts": 1})
        _seed(db, {"id": "u021", "u": "t2", "n": "B", "ph": "2",
                    "r": "测试工程师", "s": "disabled", "ts": 2})
        _seed(db, {"id": "u022", "u": "t3", "n": "C", "ph": "3",
                    "r": "开发工程师", "s": "enabled",  "ts": 3})
    finally:
        db.close()

    r = client.get("/api/users?role=测试工程师&status=enabled", headers=auth_header)
    data = r.json()["data"]
    assert data["total"] == 1
    assert data["rows"][0]["username"] == "t1"


def test_list_users_pagination(client, auth_header):
    """分页"""
    db = SessionLocal()
    try:
        for i in range(15):
            _seed(db, {"id": f"p{i:03d}", "u": f"puser{i:03d}", "n": f"U{i}",
                        "ph": "1", "r": "普通用户", "s": "enabled", "ts": i})
    finally:
        db.close()

    r = client.get("/api/users?pageSize=5&page=2", headers=auth_header)
    data = r.json()["data"]
    assert data["total"] == 16  # 1 admin + 15
    assert data["page"] == 2
    assert data["pageSize"] == 5
    assert len(data["rows"]) == 5


def test_create_user(client, auth_header):
    """新增用户"""
    r = client.post("/api/users", headers=auth_header, json={
        "username": "newone", "password": "123456", "name": "新增",
        "phone": "13800000099", "role": "测试工程师", "status": "enabled",
    })
    assert r.json()["ok"] is True
    assert r.json()["data"]["username"] == "newone"
    # 验证可以登录
    r2 = client.post("/api/auth/login", json={"username": "newone", "password": "123456"})
    assert r2.json()["ok"] is True


def test_create_user_duplicate(client, auth_header):
    """重复用户名"""
    client.post("/api/users", headers=auth_header, json={
        "username": "dup", "password": "123456", "name": "X", "role": "普通用户"
    })
    r = client.post("/api/users", headers=auth_header, json={
        "username": "dup", "password": "123456", "name": "Y", "role": "普通用户"
    })
    assert r.json()["ok"] is False
    assert "已存在" in r.json()["message"]


def test_update_user(client, auth_header):
    """编辑用户（部分字段）"""
    r1 = client.post("/api/users", headers=auth_header, json={
        "username": "toedit", "password": "123456", "name": "原名",
        "phone": "", "role": "普通用户", "status": "enabled"
    })
    assert r1.json()["ok"] is True, r1.json()
    uid = r1.json()["data"]["id"]
    r2 = client.put(f"/api/users/{uid}", headers=auth_header, json={
        "name": "新名", "phone": "13800000999"
    })
    assert r2.json()["ok"] is True
    assert r2.json()["data"]["name"] == "新名"
    assert r2.json()["data"]["phone"] == "13800000999"
    assert r2.json()["data"]["username"] == "toedit"  # 未传则不变


def test_update_user_password(client, auth_header):
    """编辑时改密码"""
    r1 = client.post("/api/users", headers=auth_header, json={
        "username": "pwuser", "password": "123456", "name": "P", "role": "普通用户"
    })
    uid = r1.json()["data"]["id"]
    client.put(f"/api/users/{uid}", headers=auth_header, json={"password": "newpass123"})

    # 旧密码失效
    r = client.post("/api/auth/login", json={"username": "pwuser", "password": "123456"})
    assert r.json()["ok"] is False
    # 新密码生效
    r = client.post("/api/auth/login", json={"username": "pwuser", "password": "newpass123"})
    assert r.json()["ok"] is True


def test_delete_user(client, auth_header):
    """删除用户"""
    r1 = client.post("/api/users", headers=auth_header, json={
        "username": "todel", "password": "123456", "name": "D", "role": "普通用户"
    })
    uid = r1.json()["data"]["id"]
    r = client.delete(f"/api/users/{uid}", headers=auth_header)
    assert r.json()["ok"] is True

    # 再查 → 404
    r = client.get(f"/api/users/{uid}", headers=auth_header)
    assert r.json()["ok"] is False
    assert r.status_code == 404


def test_delete_admin_blocked(client, auth_header, admin_user):
    """admin 不可删"""
    r = client.delete(f"/api/users/{admin_user['id']}", headers=auth_header)
    assert r.json()["ok"] is False
    assert "admin" in r.json()["message"]


def test_reset_password(client, auth_header):
    """重置密码"""
    r1 = client.post("/api/users", headers=auth_header, json={
        "username": "rstuser", "password": "123456", "name": "R", "role": "普通用户"
    })
    uid = r1.json()["data"]["id"]
    r = client.post(f"/api/users/{uid}/reset-password", headers=auth_header,
                    json={"new_password": "freshpwd123"})
    assert r.json()["ok"] is True

    r = client.post("/api/auth/login", json={"username": "rstuser", "password": "freshpwd123"})
    assert r.json()["ok"] is True


def test_toggle_status(client, auth_header):
    """启停切换"""
    r1 = client.post("/api/users", headers=auth_header, json={
        "username": "tog", "password": "123456", "name": "T", "role": "普通用户", "status": "enabled"
    })
    uid = r1.json()["data"]["id"]
    r = client.post(f"/api/users/{uid}/toggle-status", headers=auth_header)
    assert r.json()["ok"] is True
    assert r.json()["data"]["status"] == "disabled"

    r = client.post(f"/api/users/{uid}/toggle-status", headers=auth_header)
    assert r.json()["data"]["status"] == "enabled"


def test_toggle_status_admin_blocked(client, auth_header, admin_user):
    """admin 不可禁"""
    r = client.post(f"/api/users/{admin_user['id']}/toggle-status", headers=auth_header)
    assert r.json()["ok"] is False
    assert "admin" in r.json()["message"]


def test_get_user_not_found(client, auth_header):
    """不存在的 ID → 404"""
    r = client.get("/api/users/nope", headers=auth_header)
    assert r.json()["ok"] is False
    assert r.status_code == 404


def test_protected_requires_token(client):
    """未带 token 访问受保护接口 → 401"""
    r = client.get("/api/users")
    assert r.json()["ok"] is False
    assert r.status_code == 401


def test_roles_endpoint(client, auth_header):
    """角色列表"""
    r = client.get("/api/users/roles", headers=auth_header)
    assert r.json()["ok"] is True
    roles = r.json()["data"]
    values = {r["value"] for r in roles}
    assert "超级管理员" in values
    assert "测试工程师" in values
    assert len(roles) == 5
