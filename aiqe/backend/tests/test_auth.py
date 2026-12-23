"""认证相关测试：login / register / me / 失败路径"""
import time


def test_login_success(client):
    """admin/123456 登录成功 → 返回 token + user"""
    r = client.post("/api/auth/login", json={"username": "admin", "password": "123456"})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["message"] == "登录成功"
    assert "token" in body["data"]
    assert body["data"]["user"]["username"] == "admin"
    assert body["data"]["user"]["role"] == "超级管理员"
    assert "password" not in body["data"]["user"]
    assert "password_hash" not in body["data"]["user"]


def test_login_wrong_password(client):
    """密码错误 → 业务失败（不会泄露用户名是否存在）"""
    r = client.post("/api/auth/login", json={"username": "admin", "password": "wrongpwd"})
    body = r.json()
    assert body["ok"] is False
    assert body["message"] == "账号或密码错误"


def test_login_nonexistent_user(client):
    """不存在的用户 → 同样的错误（不区分）"""
    r = client.post("/api/auth/login", json={"username": "ghost", "password": "123456"})
    assert r.json()["ok"] is False
    assert r.json()["message"] == "账号或密码错误"


def test_login_missing_fields(client):
    """缺少字段 → 422 验证错误"""
    r = client.post("/api/auth/login", json={})
    assert r.status_code == 422
    assert r.json()["ok"] is False
    # 错误消息是中文（平台统一口径），不再暴露英文字段名
    assert "账号" in r.json()["message"]


def test_login_disabled_user(client):
    """禁用账号 → 登录失败"""
    from sqlalchemy import text
    from app.core.security import hash_password
    from app.db.session import SessionLocal
    db = SessionLocal()
    pwd_hash = hash_password("123456")
    db.execute(
        text("INSERT INTO users (id, username, password_hash, name, phone, role, status, created_at) "
             "VALUES (:id, :u, :p, :n, :ph, :r, :s, :ts)"),
        {"id": "u002", "u": "tester1", "p": pwd_hash, "n": "张三",
         "ph": "138", "r": "测试工程师", "s": "disabled", "ts": 0},
    )
    db.commit()
    db.close()

    r = client.post("/api/auth/login", json={"username": "tester1", "password": "123456"})
    assert r.json()["ok"] is False
    assert "禁用" in r.json()["message"]


def test_register_success(client):
    """成功注册"""
    r = client.post("/api/auth/register", json={
        "username": "newuser", "password": "123456", "confirm": "123456",
        "name": "新用户", "phone": "13800000099",
    })
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["data"]["username"] == "newuser"
    assert body["data"]["role"] == "普通用户"
    assert body["data"]["status"] == "enabled"


def test_register_password_mismatch(client):
    """两次密码不一致"""
    r = client.post("/api/auth/register", json={
        "username": "newuser1", "password": "123456", "confirm": "654321", "name": "X"
    })
    assert r.json()["ok"] is False
    assert "不一致" in r.json()["message"]


def test_register_invalid_username(client):
    """用户名格式不对（带特殊字符 - Pydantic pattern 拦截）"""
    r = client.post("/api/auth/register", json={
        "username": "ab@cd", "password": "123456", "confirm": "123456", "name": "X"
    })
    assert r.json()["ok"] is False
    # Pydantic pattern 会先拦截，msg 可能是英文；只要 ok=False 即可
    assert "账号" in r.json()["message"]


def test_register_duplicate(client):
    """用户名重复"""
    r1 = client.post("/api/auth/register", json={
        "username": "dup", "password": "123456", "confirm": "123456", "name": "A"
    })
    assert r1.json()["ok"] is True
    r2 = client.post("/api/auth/register", json={
        "username": "dup", "password": "123456", "confirm": "123456", "name": "B"
    })
    assert r2.json()["ok"] is False
    assert "已存在" in r2.json()["message"]


def test_register_phone_format(client):
    """手机号格式错"""
    r = client.post("/api/auth/register", json={
        "username": "phoneuser", "password": "123456", "confirm": "123456",
        "name": "X", "phone": "12345"
    })
    assert r.json()["ok"] is False


def test_me_with_token(client, auth_header):
    """带 token 访问 /me → 返回当前用户"""
    r = client.get("/api/auth/me", headers=auth_header)
    assert r.json()["ok"] is True
    assert r.json()["data"]["username"] == "admin"


def test_me_without_token(client):
    """无 token → 401"""
    r = client.get("/api/auth/me")
    assert r.json()["ok"] is False
    assert r.status_code == 401


def test_me_invalid_token(client):
    """无效 token → 401"""
    r = client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.token.here"})
    assert r.json()["ok"] is False
    assert r.status_code == 401
