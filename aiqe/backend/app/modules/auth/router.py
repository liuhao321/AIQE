"""auth 模块路由：/api/auth/*"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.auth import service
from app.modules.auth.schemas import LoginReq, RegisterReq

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
def login(req: LoginReq, db: Session = Depends(get_db)):
    """登录：返回 token + user（不含 password）"""
    result = service.login(db, req)
    return ok(result, message="登录成功")


@router.post("/register")
def register(req: RegisterReq, db: Session = Depends(get_db)):
    """注册：返回新 user（不返回 token，前端需再次登录）"""
    user = service.register(db, req)
    return ok(user, message="注册成功，请登录")


@router.get("/me")
def me(current_user: dict = Depends(get_current_user)):
    """当前登录用户（需要 Bearer token）"""
    # current_user 是从 DB 读到的最新数据（不含 password_hash）
    return ok({
        "id": current_user["id"],
        "username": current_user["username"],
        "name": current_user["name"],
        "phone": current_user.get("phone") or "",
        "role": current_user["role"],
        "status": current_user["status"],
        "createdAt": int(current_user["created_at"]),
    })
