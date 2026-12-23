"""automation_report 模块路由：/api/automation-reports/*

- GET    /plans?projectId=                              列出所有计划（含汇总）
- GET    /plans/{plan_id}?projectId=                    单个计划详情（汇总 + 执行列表）
- GET    /plans/{plan_id}/executions?projectId=         单个计划的执行列表
- GET    /executions/{plan_id}/{exec_id}?projectId=      单次执行详情（含用例）
- DELETE /executions/{plan_id}/{exec_id}?projectId=     删除一次执行
- GET    /executions/{plan_id}/{exec_id}/download       下载执行报告（zip）
- GET    /executions/{plan_id}/{exec_id}/custom-report  自封装 HTML 报告数据
- GET    /executions/{plan_id}/{exec_id}/download-link    刷新产物下载链接（预签名）
"""
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.automation_report import service
from app.modules.environment.router import _resolve_workspace

router = APIRouter(prefix="/automation-reports", tags=["automation_report"])


def _project_id(projectId: str) -> str:
    if not projectId or not projectId.strip():
        from app.core.exceptions import BizException

        raise BizException("必须传入 projectId")
    return projectId.strip()


@router.get("/plans")
def list_plans(
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """列出当前项目 AI-自动化测试报告 下所有计划（含汇总）"""
    ws = _resolve_workspace(db, _project_id(projectId))
    return ok(service.list_plans(ws))


@router.get("/plans/{plan_id}")
def get_plan(
    plan_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """单个计划详情：汇总 + 所有执行列表"""
    pid = _project_id(projectId)
    ws = _resolve_workspace(db, pid)
    return ok(service.get_plan_detail(ws, plan_id, pid))


@router.get("/plans/{plan_id}/executions")
def list_executions(
    plan_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """单个计划的执行列表（仅执行摘要，不含用例明细）"""
    pid = _project_id(projectId)
    ws = _resolve_workspace(db, pid)
    detail = service.get_plan_detail(ws, plan_id, pid)
    return ok(detail["executions"])


@router.get("/executions/{plan_id}/{exec_id}")
def get_execution(
    plan_id: str,
    exec_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """单次执行详情（含用例列表）"""
    pid = _project_id(projectId)
    ws = _resolve_workspace(db, pid)
    return ok(service.get_execution_detail(ws, plan_id, exec_id, pid))


@router.get("/executions/{plan_id}/{exec_id}/custom-report")
def get_custom_report(
    plan_id: str,
    exec_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """自封装 HTML 报告数据（前端嵌入 iframe / 新窗口）"""
    pid = _project_id(projectId)
    ws = _resolve_workspace(db, pid)
    return ok(service.build_custom_report(ws, plan_id, exec_id, pid))


@router.get("/executions/{plan_id}/{exec_id}/download-link")
def get_execution_download_link(
    plan_id: str,
    exec_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """刷新一次执行的产物下载链接（预签名链接有有效期，用它换新的）"""
    pid = _project_id(projectId)
    ws = _resolve_workspace(db, pid)
    return ok(service.get_download_link(ws, plan_id, exec_id, pid))


@router.delete("/executions/{plan_id}/{exec_id}")
def delete_execution(
    plan_id: str,
    exec_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """删除一次执行（删目录）"""
    ws = _resolve_workspace(db, _project_id(projectId))
    return ok(service.delete_execution(ws, plan_id, exec_id), message="已删除")


@router.get("/executions/{plan_id}/{exec_id}/download")
def download_execution(
    plan_id: str,
    exec_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """下载单次执行的完整目录（zip）"""
    ws = _resolve_workspace(db, _project_id(projectId))
    data, filename = service.build_execution_zip(ws, plan_id, exec_id)

    def _iter():
        yield data

    return StreamingResponse(
        _iter(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(data)),
        },
    )
