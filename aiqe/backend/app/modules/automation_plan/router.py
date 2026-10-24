"""automation_plan 模块路由：/api/automation-plans/*

- GET    /                          列出所有计划（按 mtime 倒序）
- GET    /{id}                       读单个计划的完整内容
- POST   /                          新建空计划（body: {name, description}）
- POST   /{id}/duplicate            复制已有计划
- PUT    /{id}                      保存计划
- DELETE /{id}                      删除计划（删目录）
- POST   /{id}/run                   启动执行（body：body: body: {skillsDir, systemPrompt}）
- GET    /{id}/runs                 列出该计划的执行记录
- GET    /{id}/runs/{run_id}        执行记录详情（含每个 flow 的状态）
- GET    /{id}/runs/{run_id}/log-file  完整日志文件（text/plain）
- GET    /{id}/runs/{run_id}/stream 实时日志流（SSE）
- GET    /{id}/runs/{run_id}/status 当前状态（实时或已落盘）
- POST   /{id}/runs/{run_id}/cancel 取消运行中的执行
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.core.exceptions import BizException
from app.db.session import get_db
from app.modules.automation_plan import service, _runner
from app.modules.automation_plan.schemas import (
    AutomationPlanCreateIn,
    AutomationPlanUpdateIn,
    AutomationRunStartIn,
)
from app.modules.environment.router import _resolve_workspace

router = APIRouter(prefix="/automation-plans", tags=["automation_plan"])


def _project_id(projectId: str) -> str:
    if not projectId or not projectId.strip():
        raise BizException("必须传入 projectId")
    return projectId.strip()


@router.get("")
def list_plans(
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """列出当前项目 AI-自动化测试计划 下所有计划"""
    ws = _resolve_workspace(db, _project_id(projectId))
    return ok(service.list_plans(ws))


@router.get("/{plan_id}")
def get_plan(
    plan_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """读单个计划的完整内容（含 flows / environment / strategy / notification）"""
    ws = _resolve_workspace(db, _project_id(projectId))
    return ok(service.get_plan(ws, plan_id))


@router.post("")
def create_plan(
    req: AutomationPlanCreateIn,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """新建空计划（V1：name + description，其他字段留空）"""
    ws = _resolve_workspace(db, _project_id(projectId))
    data = service.create_plan(ws, req.name, req.description)
    return ok(data, message="计划已创建")


@router.post("/{plan_id}/duplicate")
def duplicate_plan(
    plan_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """基于已有计划复制一份"""
    ws = _resolve_workspace(db, _project_id(projectId))
    data = service.duplicate_plan(ws, plan_id)
    return ok(data, message="已复制")


@router.put("/{plan_id}")
def update_plan(
    plan_id: str,
    req: AutomationPlanUpdateIn,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """保存计划（编辑视图：name + description + priority + environmentKey + executionStrategy + flows + notification）"""
    ws = _resolve_workspace(db, _project_id(projectId))
    data = service.update_plan(
        ws,
        plan_id,
        req.name,
        req.description,
        req.priority,
        req.environmentKey,
        req.executionStrategy,
        req.flows,
        req.notification,
    )
    return ok(data, message="已保存")


@router.delete("/{plan_id}")
def delete_plan(
    plan_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """删除计划（删目录及其下 meta.yaml；同时清空该计划的执行记录）"""
    ws = _resolve_workspace(db, _project_id(projectId))
    data = service.delete_plan(ws, plan_id)
    return ok(data, message="已删除")


# ============================================================
# 立即执行 + 执行记录（V3）
# ============================================================

@router.post("/{plan_id}/run")
def run_plan(
    plan_id: str,
    req: AutomationRunStartIn,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """启动一次执行（异步：返回 run-id 后台跑）

    - 调起 `huace-test-runner test --project-dir ... --plan-id ...`
    - 后端写目录 <workspace>/AI-自动化测试记录/<plan-id>/<run-id>/
    - 实时日志通过 GET /runs/{run_id}/stream SSE 流式读
    """
    ws = _resolve_workspace(db, _project_id(projectId))
    data = _runner.start_run(
        ws,
        plan_id,
        req.skillsDir,
        req.systemPrompt,
    )
    return ok(data, message="已启动执行")


@router.get("/{plan_id}/runs")
def list_runs(
    plan_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """列出该计划的所有执行记录（按开始时间倒序）"""
    ws = _resolve_workspace(db, _project_id(projectId))
    return ok(_runner.list_runs(ws, plan_id))


@router.get("/{plan_id}/runs/{run_id}")
def get_run(
    plan_id: str,
    run_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """执行记录详情（含每个 flow 的状态 + logFile 路径）"""
    ws = _resolve_workspace(db, _project_id(projectId))
    return ok(_runner.get_run_detail(ws, plan_id, run_id))


@router.get("/{plan_id}/runs/{run_id}/log-file")
def get_run_log(
    plan_id: str,
    run_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """读取完整日志文件（text/plain；前端详情页用）"""
    ws = _resolve_workspace(db, _project_id(projectId))
    return _runner.get_run_log_text(ws, plan_id, run_id)


@router.get("/{plan_id}/runs/{run_id}/stream")
async def stream_run(
    plan_id: str,
    run_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """SSE：实时回显执行器日志"""
    ws = _resolve_workspace(db, _project_id(projectId))
    return await _runner.stream_run_logs(ws, plan_id, run_id)


@router.get("/{plan_id}/runs/{run_id}/status")
def get_run_status(
    plan_id: str,
    run_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """当前运行状态（实时 or 已落盘）"""
    ws = _resolve_workspace(db, _project_id(projectId))
    return ok(_runner.get_run_status(ws, plan_id, run_id))


@router.post("/{plan_id}/runs/{run_id}/cancel")
def cancel_run(
    plan_id: str,
    run_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """强制终止运行中的执行（已结束的返回 BizException）"""
    ws = _resolve_workspace(db, _project_id(projectId))
    return ok(_runner.cancel_run(ws, plan_id, run_id), message="已终止")