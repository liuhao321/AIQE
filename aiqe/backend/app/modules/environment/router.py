"""environment 模块路由：/api/environments"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.core.exceptions import BizException, NotFound
from app.db.session import get_db
from app.modules.environment import service
from app.modules.environment.schemas import EnvironmentCreate, EnvironmentUpdate
from app.modules.project import service as project_service

router = APIRouter(prefix="/environments", tags=["environment"])


def _resolve_workspace(db: Session, project_id: str) -> str:
    if not project_id or not project_id.strip():
        raise BizException("必须传入 projectId")
    p = project_service.get_project(db, project_id)
    path = (p.get("workspace_path") or "").strip()
    if not path:
        raise NotFound("项目未配置工作空间路径")
    return path


@router.get("")
def list_environments(
    projectId: str = Query(...),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    return ok(service.list_environments(ws))


@router.get("/{env_key}")
def get_environment(
    env_key: str,
    projectId: str = Query(...),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    return ok(service.get_environment(ws, env_key))


@router.post("")
def create_environment(
    req: EnvironmentCreate,
    projectId: str = Query(...),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    from app.modules.env_var import service as variables
    fields = variables.list_env_vars(ws, req.copyStructureFrom) if req.copyStructureFrom else []
    env = service.create_environment(ws, req.key, req.name, req.description)
    if fields:
        variables._write_env_vars(ws, req.key, {r["key"]:{"description":r["description"],"value":""} for r in fields})
        env = service.get_environment(ws, req.key)
    return ok(env, message="创建成功")


@router.put("/{env_key}")
def update_environment(
    env_key: str,
    req: EnvironmentUpdate,
    projectId: str = Query(...),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    env = service.update_environment(
        ws, env_key, name=req.name, description=req.description, enabled=req.enabled,
    )
    return ok(env, message="更新成功")


@router.delete("/{env_key}")
def delete_environment(
    env_key: str,
    projectId: str = Query(...),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    service.delete_environment(ws, env_key)
    return ok(message="删除成功")


@router.post("/{env_key}/set-default")
def set_default_environment(
    env_key: str,
    projectId: str = Query(...),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    env = service.set_default_environment(ws, env_key)
    return ok(env, message="已设为默认环境")


@router.post("/{env_key}/toggle")
def toggle_environment(
    env_key: str,
    projectId: str = Query(...),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    env = service.toggle_environment(ws, env_key)
    return ok(env, message="切换成功")


@router.get("/{env_key}/compare")
def compare(env_key:str, other:str, projectId:str, db:Session=Depends(get_db),user=Depends(get_current_user)):
    from app.modules.env_var.service import list_env_vars
    ws=_resolve_workspace(db,projectId)
    def read(key):
        service.validate_env_key(key)
        return {v["key"]:v["value"] for v in list_env_vars(ws,key)}
    left,right=read(env_key),read(other)
    def state(values,key):
        return "缺少" if key not in values else "已配置" if values[key] else "空值"
    return ok([dict(key=k,left=state(left,k),right=state(right,k),same=left.get(k)==right.get(k))
               for k in sorted(left.keys()|right.keys())])
