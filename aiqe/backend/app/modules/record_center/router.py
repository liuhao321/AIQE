"""record_center 模块路由：/api/record-center/*

- GET  /record-center/status  当前录制状态
- POST /record-center/start   启动录制
- POST /record-center/stop    停止录制

录制要落在**项目工作空间**里，所以 start 必须带 projectId。
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.environment.router import _resolve_workspace
from app.modules.record_center import service
from app.modules.record_center.schemas import RecordOut, RecordStart

router = APIRouter(prefix="/record-center", tags=["record_center"])


@router.get("/status")
def get_status(
    _db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """当前录制状态"""
    return ok(RecordOut(**service.status()).model_dump())


@router.post("/start")
def start_record(
    req: RecordStart,
    projectId: str = Query(..., description="项目 id（录制落在它的工作空间里）"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """启动录制

    启动后把控制面板地址告诉用户：被测客户端的代理指向 `proxyAddress`，
    用户在控制面板点「停止录制」即可结束。
    """
    workspace = _resolve_workspace(db, projectId)
    snap = service.start(
        workspace,
        output_dir=req.output_dir,
        resource_filter=req.resource_filter,
        open_browser=req.open_browser,
    )
    return ok(RecordOut(**snap).model_dump(), message="录制已启动")


@router.post("/stop")
def stop_record(
    _db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """停止录制"""
    result = service.stop()
    return ok(
        RecordOut(
            recording=False,
            batchId=result.get("batchId", ""),
            batchDir=result.get("batchDir", ""),
            rawFiles=result.get("rawFiles") or [],
            message=result.get("message", ""),
        ).model_dump(),
        message=result.get("message", "录制已停止"),
    )
