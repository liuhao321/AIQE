"""auth 模块业务逻辑（登录/注册/当前用户）

全部用 raw SQL 实现，避免 ORM model 依赖；表 schema 见 init_db.sql
"""
import re
import time
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.core.exceptions import Forbidden, BizException, Conflict, Unauthorized
from app.core.security import create_access_token, hash_password, verify_password
from app.modules.auth.schemas import LoginReq, RegisterReq, UserOut

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{3,20}$")
PHONE_RE = re.compile(r"^1[3-9]\d{9}$")


def _row_to_user_dict(row) -> dict:
    """SQLAlchemy Row -> dict（包含 created_at 时间戳）"""
    return dict(row._mapping)


def get_user_by_username(db: Session, username: str) -> dict | None:
    row = db.execute(
        text("SELECT id, username, password_hash, name, phone, role, status, created_at "
             "FROM users WHERE username = :u"),
        {"u": username},
    ).first()
    return _row_to_user_dict(row) if row else None


def get_user_by_id(db: Session, user_id: str) -> dict | None:
    row = db.execute(
        text("SELECT id, username, password_hash, name, phone, role, status, created_at "
             "FROM users WHERE id = :i"),
        {"i": user_id},
    ).first()
    return _row_to_user_dict(row) if row else None


def login(db: Session, req: LoginReq) -> dict:
    """登录：返回 {token, user}；业务异常由 raise 抛出"""
    user = get_user_by_username(db, req.username.strip())
    if not user:
        raise BizException("账号或密码错误")
    if not verify_password(req.password, user["password_hash"]):
        raise BizException("账号或密码错误")
    if user["status"] == "disabled":
        raise BizException("账号已被禁用，请联系管理员")

    token = create_access_token({"sub": user["id"], "username": user["username"]})
    return {
        "token": token,
        "user": UserOut.from_row(user).model_dump(),
    }


def register(db: Session, req: RegisterReq) -> dict:
    """注册：返回新用户（不含 token，前端自行登录）"""
    if not settings.ALLOW_REGISTRATION:
        raise Forbidden("请联系管理员创建账号")
    username = req.username.strip()
    password = req.password
    confirm = req.confirm
    name = req.name.strip()
    phone = req.phone.strip()

    # 校验（与前端 api/auth.js#register 行为一致）
    if not USERNAME_RE.match(username):
        raise BizException("账号为 3-20 位字母/数字/下划线")
    if len(password) < 6:
        raise BizException("密码长度至少 6 位")
    if password != confirm:
        raise BizException("两次输入的密码不一致")
    if not name:
        raise BizException("请输入姓名")
    if phone and not PHONE_RE.match(phone):
        raise BizException("手机号格式不正确")
    if get_user_by_username(db, username):
        raise Conflict("账号已存在")

    new_id = "u" + datetime.now().strftime("%y%m%d%H%M%S") + str(int(time.time() * 1000))[-3:]
    db.execute(
        text("""
            INSERT INTO users (id, username, password_hash, name, phone, role, status, created_at)
            VALUES (:id, :u, :p, :n, :ph, :r, :s, :ts)
        """),
        {
            "id": new_id,
            "u": username,
            "p": hash_password(password),
            "n": name,
            "ph": phone,
            "r": "普通用户",
            "s": "enabled",
            "ts": int(time.time() * 1000),
        },
    )
    db.commit()

    user = get_user_by_id(db, new_id)
    return UserOut.from_row(user).model_dump()
