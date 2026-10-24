"""FastAPI 公共依赖：get_db、get_current_user"""
from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.core.exceptions import Unauthorized
from app.core.security import decode_token
from app.db.session import get_db
from app.modules.auth.service import get_user_by_id


def get_current_user(
    authorization: str | None = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> dict:
    """从 Authorization: Bearer <token> 解析当前用户

    返回用户 dict（不含 password_hash）；失败抛 Unauthorized
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise Unauthorized("未登录或登录已失效")

    token = authorization.split(" ", 1)[1].strip()
    payload = decode_token(token)
    if not payload or "sub" not in payload:
        raise Unauthorized("Token 无效或已过期")

    user = get_user_by_id(db, payload["sub"])
    if not user:
        raise Unauthorized("用户不存在")
    if user.get("status") == "disabled":
        raise Unauthorized("账号已被禁用")
    return user
