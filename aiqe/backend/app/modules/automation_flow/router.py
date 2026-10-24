"""automation_flow 模块路由：/api/automation-flows/*

- GET    /                          列目录里全部编排（按 mtime 倒序）
- GET    /{id}                       读单个 yaml 完整内容
- POST   /                          新建空编排（body: {name, description}）
- POST   /{id}/duplicate            复制已有编排
- PUT    /{id}                      保存编排（编辑视图；body: {name, description, case_flows}）
- DELETE /{id}                      删除编排
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.automation_flow import service
from app.modules.automation_flow.schemas import AutomationFlowCreateIn, AutomationFlowUpdateIn
from app.modules.environment.router import _resolve_workspace

router = APIRouter(prefix="/automation-flows", tags=["automation_flow"])


def _project_id(projectId: str) -> str:
    if not projectId or not projectId.strip():
        from app.core.exceptions import BizException
        raise BizException("必须传入 projectId")
    return projectId.strip()


@router.get("")
def list_flows(
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, _project_id(projectId))
    return ok(service.list_flows(ws))


@router.get("/{flow_id}")
def get_flow(
    flow_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, _project_id(projectId))
    return ok(service.get_flow(ws, flow_id))


@router.post("")
def create_flow(
    req: AutomationFlowCreateIn,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, _project_id(projectId))
    data = service.create_flow(ws, req.name, req.description)
    return ok(data, message="编排已创建")


@router.post("/{flow_id}/duplicate")
def duplicate_flow(
    flow_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, _project_id(projectId))
    data = service.duplicate_flow(ws, flow_id)
    return ok(data, message="已复制")


@router.put("/{flow_id}")
def update_flow(
    flow_id: str,
    req: AutomationFlowUpdateIn,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """保存编排：name + description + case_flows（priority/tags 保持原样）"""
    ws = _resolve_workspace(db, _project_id(projectId))
    data = service.update_flow(ws, flow_id, req.name, req.description, req.case_flows)
    return ok(data, message="已保存")


@router.delete("/{flow_id}")
def delete_flow(
    flow_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, _project_id(projectId))
    data = service.delete_flow(ws, flow_id)
    return ok(data, message="已删除")
