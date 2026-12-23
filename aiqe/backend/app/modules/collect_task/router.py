"""后台采集任务 API

- `POST /collect-tasks`            新建任务（投递到队列，进程内跑）
- `GET  /collect-tasks`            列出任务
- `GET  /collect-tasks/{id}`       任务详情
- `POST /collect-tasks/{id}/stop`  终止任务
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.exceptions import BizException, NotFound
from app.db.session import get_db
from app.core.deps import get_current_user
from app.modules.project.access import authorize, admin
from app.modules.collect_task import queue as task_queue
from app.modules.collect_task import service as task_service
from app.modules.collect_task.schemas import CollectTaskCreate, CollectTaskOut

router = APIRouter(prefix="/collect-tasks", tags=["采集任务"])


def _to_out(task: dict) -> dict:
    return CollectTaskOut(
        id=task["id"],
        projectId=task.get("project_id", ""),
        status=task.get("status", ""),
        progress=int(task.get("progress") or 0),
        total=int(task.get("total") or 0),
        message=task.get("message", ""),
        moduleName=task.get("module_name", ""),
        urls=task.get("urls") or [],
        outputDir=task.get("output_dir", ""),
        result=task.get("result") or {},
        createdAt=int(task.get("created_at") or 0),
        updatedAt=int(task.get("updated_at") or 0),
    ).model_dump()


@router.post("")
def create_task(
    req: CollectTaskCreate,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """新建一个后台采集任务"""
    urls = [u.strip() for u in (req.urls or []) if u and u.strip()]
    if not urls:
        raise BizException("要采集的页面地址不能为空")
    task = task_service.create_task(
        db,
        project_id=projectId,
        user_id=user.get("id", ""),
        agent_id=req.agentId,
        session_id=req.sessionId,
        base_url=req.baseUrl,
        module_name=req.moduleName or "采集",
        urls=urls,
    )
    how = task_queue.dispatch(task["id"])
    return ok({**_to_out(task), "dispatch": how}, message="任务已创建")


@router.get("")
def list_tasks(
    projectId: str = Query("", description="项目 id（留空 = 不过滤）"),
    limit: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """列出采集任务"""
    if not projectId and not admin(user):
        raise BizException("请选择项目")
    tasks = task_service.list_tasks(db, project_id=projectId, limit=limit)
    return ok([_to_out(t) for t in tasks])


@router.get("/{task_id}")
def get_task(
    task_id: str,
    projectId: str = Query("", description="项目 id"),
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """任务详情"""
    task = task_service.get_task(db, task_id)
    if task is None:
        raise NotFound("任务不存在")
    if projectId and task.get("project_id") != projectId:
        raise NotFound("任务不存在")
    authorize(db,user,task["project_id"])
    return ok(_to_out(task))


@router.post("/{task_id}/stop")
def stop_task(
    task_id: str,
    projectId: str = Query("", description="项目 id"),
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """终止任务"""
    task = task_service.get_task(db, task_id)
    if task is None:
        raise NotFound("任务不存在")
    if projectId and task.get("project_id") != projectId:
        raise NotFound("任务不存在")
    authorize(db,user,task["project_id"],write=True)
    stopped = task_service.request_stop(db, task_id)
    task_queue.stop_inline(task_id)
    return ok({"stopped": stopped}, message="已请求终止" if stopped else "任务不在运行中")
