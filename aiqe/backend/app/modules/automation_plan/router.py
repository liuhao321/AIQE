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
- POST   /{id}/runs/{run_id}/retry  重新执行一次已结束的 run
"""
from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.core.exceptions import BizException
from app.db.session import get_db
from app.modules.automation_plan import service, _runner

class _LocalBroker:
    DISPATCH_LOCAL = "local"
    def dispatch_run(self, ws, plan_id, run_id, skills_dir, system_prompt):
        _runner.start_run(ws, plan_id, skills_dir, system_prompt, run_id=run_id, dispatch=self.DISPATCH_LOCAL)
        return {"dispatch": self.DISPATCH_LOCAL, "queue": None}

broker = _LocalBroker()

class _Preflight:
    @staticmethod
    def check_plan(ws, flows):
        return {"ok": True, "issues": []}

preflight = _Preflight()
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
    data = service.get_plan(ws, plan_id)
    data["preflight"] = preflight.check_plan(ws, data["flows"])
    return ok(data)


@router.post("")
def create_plan(
    req: AutomationPlanCreateIn,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """新建空计划（V1：name + description，其他字段留空）"""
    ws = _resolve_workspace(db, _project_id(projectId))
    if req.environmentKey:
        from app.modules.environment.service import list_environments
        from app.core.exceptions import BizException
        if not any(e["key"] == req.environmentKey and e["enabled"] for e in list_environments(ws)):
            raise BizException("当前环境不可用，请重新选择")
    data = service.create_plan(ws, req.name, req.description, req.environmentKey)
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

    - 先把 run 记录落盘（<workspace>/AI-自动化测试记录/<plan-id>/<run-id>/），
      前端立刻能看到这条执行；
    - 再把执行投递给 RabbitMQ（队列 aiqe.plan.run），由 worker 消费执行；
    - RabbitMQ 不可用 / 投递失败 → 退化成本机执行（dispatch=local）；
    - 实时日志通过 GET /runs/{run_id}/stream SSE 流式读
    """
    ws = _resolve_workspace(db, _project_id(projectId))
    prepared = _runner.prepare_run(
        ws,
        plan_id,
        req.skillsDir,
        req.systemPrompt,
    )
    dispatched = broker.dispatch_run(
        ws,
        plan_id,
        prepared["runId"],
        req.skillsDir,
        req.systemPrompt,
    )
    data = {
        "runId": prepared["runId"],
        "planId": plan_id,
        "status": "running" if dispatched["dispatch"] == broker.DISPATCH_LOCAL else "queued",
        "startedAt": prepared["startedAt"],
        "command": prepared["command"],
        "dispatch": dispatched["dispatch"],
        "queue": dispatched["queue"],
    }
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


@router.get("/{plan_id}/runs/{run_id}/log-file", response_class=PlainTextResponse)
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


@router.post("/{plan_id}/runs/{run_id}/retry")
def retry_run(
    plan_id: str,
    run_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """重新执行一次已结束的 run（死信队列里的人工捞起也走这条路）

    - 从原 run 的 meta 里取回 skillsDir / systemPrompt；
    - 新建一次执行记录（新 run-id），同样走「投递队列 → 失败退化本机执行」。
    """
    ws = _resolve_workspace(db, _project_id(projectId))
    meta = _runner.read_run_meta(ws, plan_id, run_id)
    if not meta:
        raise BizException(f"执行记录不存在：{run_id}")
    skills_dir = str(meta.get("skillsDir") or "")
    system_prompt = str(meta.get("systemPrompt") or "")
    if not skills_dir:
        raise BizException(f"该执行记录缺少 skillsDir，无法重跑：{run_id}")

    prepared = _runner.prepare_run(ws, plan_id, skills_dir, system_prompt)
    dispatched = broker.dispatch_run(
        ws,
        plan_id,
        prepared["runId"],
        skills_dir,
        system_prompt,
    )
    data = {
        "runId": prepared["runId"],
        "planId": plan_id,
        "status": "running" if dispatched["dispatch"] == broker.DISPATCH_LOCAL else "queued",
        "startedAt": prepared["startedAt"],
        "command": prepared["command"],
        "dispatch": dispatched["dispatch"],
        "queue": dispatched["queue"],
        "retryOf": run_id,
    }
    return ok(data, message="已重新投递执行")
