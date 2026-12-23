"""env_var 模块路由：/api/env-vars"""
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.core.exceptions import BizException
from app.db.session import get_db
from app.modules.env_var import service
from app.modules.env_var.schemas import BulkCreate, EnvVarCreate
from app.modules.environment.router import _resolve_workspace

router = APIRouter(prefix="/env-vars", tags=["env_var"])


def _env(env: str) -> str:
    if not env or not env.strip():
        raise BizException("必须传入 env 参数")
    return env.strip()


@router.get("")
def list_env_vars(
    projectId: str = Query(...),
    env: str = Query(...),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    return ok(service.list_env_vars(ws, _env(env)))


@router.post("")
async def create_env_var(
    request: Request,
    projectId: str = Query(...),
    env: str = Query(...),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    raw = await request.json()
    if isinstance(raw, dict) and isinstance(raw.get("items"), list):
        req = BulkCreate.model_validate(raw)
        items = [i.model_dump() for i in req.items]
        ws = _resolve_workspace(db, projectId)
        data = service.bulk_create_env_vars(ws, _env(env), items)
        return ok(data, message=f"批量新增 {len(items)} 个变量成功")

    req = EnvVarCreate.model_validate(raw)
    ws = _resolve_workspace(db, projectId)
    data = service.create_env_var(ws, _env(env), req.key, req.description, req.value)
    return ok(data, message="新增变量成功")


@router.post("/bulk")
def bulk_create(
    req: BulkCreate,
    projectId: str = Query(...),
    env: str = Query(...),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    items = [i.model_dump() for i in req.items]
    ws = _resolve_workspace(db, projectId)
    data = service.bulk_create_env_vars(ws, _env(env), items)
    return ok(data, message=f"批量新增 {len(items)} 个变量成功")


@router.put("/{key}")
async def update_env_var(
    key: str,
    request: Request,
    projectId: str = Query(...),
    env: str = Query(...),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    raw = await request.json() or {}
    description: Optional[str] = raw.get("description")
    value: Optional[str] = raw.get("value")
    ws = _resolve_workspace(db, projectId)
    data = service.update_env_var(ws, _env(env), key, description=description, value=value)
    return ok(data, message="更新成功")


@router.delete("/{key}")
def delete_env_var(
    key: str,
    projectId: str = Query(...),
    env: str = Query(...),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    data = service.delete_env_var(ws, _env(env), key)
    return ok(data, message="删除成功")


@router.post("/reload")
def reload_env_vars(
    projectId: str = Query(...),
    env: str = Query(...),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    data = service.reload_env_vars(ws, _env(env))
    return ok(data, message="已重新加载")
