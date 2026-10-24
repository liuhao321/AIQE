"""user 模块路由：/api/users/*"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.user import service
from app.modules.user.schemas import (
    ListUsersResp,
    ResetPasswordReq,
    RoleItem,
    UserCreate,
    UserUpdate,
)

router = APIRouter(prefix="/users", tags=["user"])


@router.get("")
def list_users(
    keyword: str = Query(default="", max_length=50),
    role: str = Query(default="", max_length=20),
    status: str = Query(default="", max_length=10),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=200),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """用户列表（需登录）"""
    result = service.list_users(db, keyword, role, status, page, pageSize)
    return ok(result)


@router.get("/roles")
def list_roles(_user: dict = Depends(get_current_user)):
    """角色枚举列表（需登录）"""
    return ok([RoleItem(**r).model_dump() for r in service.ROLES])


@router.get("/{user_id}")
def get_user(user_id: str, db: Session = Depends(get_db), _user: dict = Depends(get_current_user)):
    """用户详情"""
    return ok(service.get_user(db, user_id).model_dump())


@router.post("")
def create_user(
    req: UserCreate, db: Session = Depends(get_db), _user: dict = Depends(get_current_user)
):
    """新增用户"""
    user = service.add_user(db, req.model_dump())
    return ok(user.model_dump(), message="创建成功")


@router.put("/{user_id}")
def update_user(
    user_id: str,
    req: UserUpdate,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """编辑用户（部分字段更新）"""
    user = service.update_user(db, user_id, req.model_dump(exclude_unset=True))
    return ok(user.model_dump(), message="保存成功")


@router.delete("/{user_id}")
def delete_user(
    user_id: str, db: Session = Depends(get_db), _user: dict = Depends(get_current_user)
):
    """删除用户（admin 不可删）"""
    service.delete_user(db, user_id)
    return ok(message="删除成功")


@router.post("/{user_id}/reset-password")
def reset_password(
    user_id: str,
    req: ResetPasswordReq,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """重置密码"""
    service.reset_password(db, user_id, req.new_password)
    return ok(message="密码已重置")


@router.post("/{user_id}/toggle-status")
def toggle_status(
    user_id: str, db: Session = Depends(get_db), _user: dict = Depends(get_current_user)
):
    """启停切换（admin 不可禁）"""
    user = service.toggle_status(db, user_id)
    return ok(user.model_dump(), message="状态已更新")
