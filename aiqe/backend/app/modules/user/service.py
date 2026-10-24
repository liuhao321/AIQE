"""user 模块业务逻辑：CRUD + 重置密码 + 启停 + 角色列表

与前端 Part2/web/src/api/user.js 完全对齐
"""
import re
import time
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import BizException, Conflict, Forbidden, NotFound
from app.core.security import hash_password
from app.modules.auth.schemas import UserOut

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{3,20}$")
PHONE_RE = re.compile(r"^1[3-9]\d{9}$")

# 与前端保持完全一致的角色枚举
ROLES = [
    {"value": "超级管理员", "label": "超级管理员"},
    {"value": "测试工程师", "label": "测试工程师"},
    {"value": "开发工程师", "label": "开发工程师"},
    {"value": "普通用户",   "label": "普通用户"},
    {"value": "只读用户",   "label": "只读用户"},
]
ROLE_VALUES = {r["value"] for r in ROLES}


def _row_to_user_dict(row) -> dict:
    return dict(row._mapping)


def _to_user_out(row) -> UserOut:
    d = _row_to_user_dict(row) if not isinstance(row, dict) else row
    return UserOut.from_row(d)


def list_users(
    db: Session,
    keyword: str = "",
    role: str = "",
    status: str = "",
    page: int = 1,
    pageSize: int = 10,
) -> dict:
    """列表+分页+筛选。keyword 匹配 username/name/phone"""
    where = ["1=1"]
    params: dict = {}
    if keyword:
        kw = f"%{keyword}%"
        where.append("(username LIKE :kw OR name LIKE :kw OR phone LIKE :kw)")
        params["kw"] = kw
    if role:
        where.append("role = :role")
        params["role"] = role
    if status:
        where.append("status = :status")
        params["status"] = status
    where_sql = " AND ".join(where)

    total = db.execute(text(f"SELECT COUNT(*) FROM users WHERE {where_sql}"), params).scalar()

    offset = (page - 1) * pageSize
    params["limit"] = pageSize
    params["offset"] = offset
    rows = db.execute(
        text(f"""
            SELECT id, username, name, phone, role, status, created_at
            FROM users WHERE {where_sql}
            ORDER BY created_at DESC
            LIMIT :limit OFFSET :offset
        """),
        params,
    ).fetchall()
    return {
        "rows": [_to_user_out(r).model_dump() for r in rows],
        "total": int(total),
        "page": page,
        "pageSize": pageSize,
    }


def get_user(db: Session, user_id: str) -> UserOut:
    row = db.execute(
        text("SELECT id, username, name, phone, role, status, created_at FROM users WHERE id = :i"),
        {"i": user_id},
    ).first()
    if not row:
        raise NotFound("用户不存在")
    return _to_user_out(row)


def _validate_user_fields(username: str, password: str | None, name: str | None,
                         phone: str | None, role: str | None, ignore_id: str | None = None) -> None:
    """通用字段校验（用于 add 和 update）"""
    if username is not None and not USERNAME_RE.match(username):
        raise BizException("账号为 3-20 位字母/数字/下划线")
    if password is not None and len(password) < 6:
        raise BizException("密码长度至少 6 位")
    if name is not None and not name:
        raise BizException("请输入姓名")
    if phone and not PHONE_RE.match(phone):
        raise BizException("手机号格式不正确")
    if role is not None and not role:
        raise BizException("请选择角色")
    if role is not None and role not in ROLE_VALUES:
        raise BizException("角色不合法")


def add_user(db: Session, data: dict) -> UserOut:
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    name = (data.get("name") or "").strip()
    phone = (data.get("phone") or "").strip()
    role = data.get("role") or ""
    status = data.get("status") or "enabled"

    _validate_user_fields(username, password, name, phone, role)

    # 唯一性
    if db.execute(text("SELECT 1 FROM users WHERE username = :u"), {"u": username}).first():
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
            "r": role,
            "s": status,
            "ts": int(time.time() * 1000),
        },
    )
    db.commit()
    return get_user(db, new_id)


def update_user(db: Session, user_id: str, data: dict) -> UserOut:
    # 存在性 + 账号保护
    cur_row = db.execute(
        text("SELECT id, username, status FROM users WHERE id = :i"), {"i": user_id}
    ).first()
    if not cur_row:
        raise NotFound("用户不存在")
    cur = _row_to_user_dict(cur_row)
    if cur["username"] == "admin":
        # admin 账号部分字段不可改
        if "username" in data and data["username"] != "admin":
            raise BizException("admin 账号不可修改")
        if "password" in data and data["password"]:
            raise BizException("admin 账号不可通过此接口修改密码")

    # 唯一性（如果要改 username）
    new_username = data.get("username")
    if new_username and new_username != cur["username"]:
        if db.execute(text("SELECT 1 FROM users WHERE username = :u"), {"u": new_username}).first():
            raise Conflict("账号已存在")

    # 字段校验
    _validate_user_fields(
        data.get("username"),
        data.get("password"),
        data.get("name"),
        data.get("phone"),
        data.get("role"),
        ignore_id=user_id,
    )

    # 构建 UPDATE
    sets, params = [], {"id": user_id}
    for field, col in [("name", "name"), ("phone", "phone"), ("role", "role"),
                       ("status", "status"), ("username", "username")]:
        if field in data and data[field] is not None:
            sets.append(f"{col} = :{col}")
            params[col] = (data[field] or "").strip() if field == "phone" else data[field]
    if "password" in data and data["password"]:
        sets.append("password_hash = :pwd")
        params["pwd"] = hash_password(data["password"])

    if not sets:
        # 无字段更新，直接返回当前
        return get_user(db, user_id)

    db.execute(
        text(f"UPDATE users SET {', '.join(sets)} WHERE id = :id"),
        params,
    )
    db.commit()
    return get_user(db, user_id)


def delete_user(db: Session, user_id: str) -> None:
    row = db.execute(text("SELECT id, username FROM users WHERE id = :i"), {"i": user_id}).first()
    if not row:
        raise NotFound("用户不存在")
    if row._mapping["username"] == "admin":
        raise Forbidden("内置 admin 账号不允许删除")
    db.execute(text("DELETE FROM users WHERE id = :i"), {"i": user_id})
    db.commit()


def reset_password(db: Session, user_id: str, new_password: str) -> None:
    if not new_password or len(new_password) < 6:
        raise BizException("密码长度至少 6 位")
    if not db.execute(text("SELECT 1 FROM users WHERE id = :i"), {"i": user_id}).first():
        raise NotFound("用户不存在")
    db.execute(
        text("UPDATE users SET password_hash = :p WHERE id = :i"),
        {"p": hash_password(new_password), "i": user_id},
    )
    db.commit()


def toggle_status(db: Session, user_id: str) -> UserOut:
    row = db.execute(
        text("SELECT id, username, status FROM users WHERE id = :i"), {"i": user_id}
    ).first()
    if not row:
        raise NotFound("用户不存在")
    if row._mapping["username"] == "admin":
        raise Forbidden("内置 admin 账号不允许禁用")
    new_status = "disabled" if row._mapping["status"] == "enabled" else "enabled"
    db.execute(
        text("UPDATE users SET status = :s WHERE id = :i"),
        {"s": new_status, "i": user_id},
    )
    db.commit()
    return get_user(db, user_id)
