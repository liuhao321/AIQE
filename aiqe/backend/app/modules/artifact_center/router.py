"""产物中心 API

- POST /artifacts/upload            上传工作空间里的一个文件到对象存储
- GET  /artifacts                    列出产物
- GET  /artifacts/{id}/link          取新鲜下载链接
- GET  /artifacts/infra              基础设施连通情况（redis / rabbitmq / minio）
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.common import infra
from app.common.response import ok
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.artifact_center import service
from app.modules.environment.router import _resolve_workspace

router = APIRouter(prefix="/artifacts", tags=["产物中心"])


@router.post("/upload")
def upload(
    path: str = Query(..., description="工作空间内的相对路径"),
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """把工作空间里的一个文件上传到对象存储，返回下载链接"""
    workspace = _resolve_workspace(db, projectId)
    item = service.upload_artifact(db, projectId, workspace, path)
    return ok(item, message="已上传")


@router.get("")
def list_artifacts(
    projectId: str = Query(..., description="项目 id"),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """列出产物（含现算的下载链接）"""
    return ok(service.list_artifacts(db, projectId, limit))


@router.get("/{artifact_id}/link")
def get_link(
    artifact_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """取一个产物的下载链接（预签名，有时效）"""
    return ok(service.get_link(db, projectId, artifact_id))


@router.get("/infra/health")
def infra_health(
    _db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """基础设施连通情况"""
    return ok(infra.health())
