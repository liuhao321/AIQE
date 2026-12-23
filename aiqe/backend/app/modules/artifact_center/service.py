"""产物中心：把工作空间里的文件存进对象存储（MinIO）

**为什么要有**：AI 产出的东西（测试报告、采集截图、接口文档）目前只躺在
项目工作空间里 —— 用户要拿去给别人看，只能登平台翻文件树。
存一份到对象存储后，可以给一个**带有效期的下载链接**，直接发给别人。

**本地副本保留**：AI 自己读文件仍然走本地（Read 工具），对象存储是多一份。

对象命名规则：projectId + 工作空间内相对路径（与采集产物同一套规则）。
"""
from __future__ import annotations

import logging
import time
import uuid
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.common import infra
from app.core.exceptions import BizException, NotFound

logger = logging.getLogger("app.artifact_center.service")

# 常见文件类型（够用即可，不追求完整 MIME 表）
_CONTENT_TYPES = {
    ".html": "text/html",
    ".htm": "text/html",
    ".md": "text/markdown",
    ".txt": "text/plain",
    ".json": "application/json",
    ".csv": "text/csv",
    ".xml": "application/xml",
    ".yaml": "application/yaml",
    ".yml": "application/yaml",
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".zip": "application/zip",
}


def _now_ms() -> int:
    return int(time.time() * 1000)


def safe_local_path(workspace_path: str, rel_path: str) -> Path:
    """把工作空间内的相对路径解析成绝对路径；越界直接拒绝"""
    root = Path(workspace_path).resolve()
    candidate = (root / rel_path).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        raise BizException("路径超出项目工作空间范围，已拒绝") from None
    if not candidate.is_file():
        raise NotFound("文件不存在")
    return candidate


def object_name_for(project_id: str, workspace_path: str, rel_path: str) -> str:
    """对象名：projectId + 工作空间内相对路径（正斜杠）

    注意：相对路径要相对**工作空间**解析，不是相对当前目录。
    """
    root = Path(workspace_path).resolve()
    target = (root / rel_path).resolve()
    try:
        rel = target.relative_to(root).as_posix()
    except ValueError:
        rel = target.name
    return f"{project_id}/{rel}"


def upload_artifact(
    db: Session, project_id: str, workspace_path: str, rel_path: str
) -> dict:
    """把一个工作空间内的文件上传到对象存储，返回记录 + 下载链接"""
    local = safe_local_path(workspace_path, rel_path)
    obj_name = object_name_for(project_id, workspace_path, rel_path)
    uploaded = infra.upload_file(str(local), obj_name)
    if not uploaded:
        raise BizException("对象存储不可用，文件未能上传（本地文件不受影响）")

    stat = local.stat()
    content_type = _CONTENT_TYPES.get(local.suffix.lower(), "")
    artifact_id = f"ar{int(time.time() * 1000)}{uuid.uuid4().hex[:6]}"
    db.execute(
        text(
            "INSERT INTO artifact_records "
            "(id, project_id, object_name, local_path, size, content_type, created_at) "
            "VALUES (:id, :pid, :obj, :local, :size, :ct, :now)"
        ),
        {
            "id": artifact_id,
            "pid": project_id,
            "obj": obj_name,
            "local": rel_path,
            "size": stat.st_size,
            "ct": content_type,
            "now": _now_ms(),
        },
    )
    db.commit()
    return {
        "id": artifact_id,
        "objectName": obj_name,
        "localPath": rel_path,
        "size": stat.st_size,
        "contentType": content_type,
        "downloadUrl": infra.presigned_url(obj_name),
        "createdAt": _now_ms(),
    }


def list_artifacts(db: Session, project_id: str, limit: int = 50) -> list[dict]:
    """列出产物（链接现算，不存会过期的 URL）"""
    rows = db.execute(
        text(
            "SELECT * FROM artifact_records WHERE project_id = :pid "
            "ORDER BY created_at DESC LIMIT :lim"
        ),
        {"pid": project_id, "lim": max(1, min(int(limit or 50), 200))},
    ).fetchall()
    out = []
    for row in rows:
        data = dict(row._mapping)
        data["downloadUrl"] = infra.presigned_url(data.get("object_name", ""))
        out.append(data)
    return out


def get_link(db: Session, project_id: str, artifact_id: str) -> dict:
    """取一个产物的新鲜下载链接"""
    row = db.execute(
        text(
            "SELECT * FROM artifact_records WHERE id = :id AND project_id = :pid"
        ),
        {"id": artifact_id, "pid": project_id},
    ).fetchone()
    if row is None:
        raise NotFound("产物不存在")
    data = dict(row._mapping)
    url = infra.presigned_url(data.get("object_name", ""))
    if not url:
        raise BizException("对象存储不可用，暂时无法生成下载链接")
    return {
        "id": data["id"],
        "objectName": data["object_name"],
        "localPath": data["local_path"],
        "size": data["size"],
        "downloadUrl": url,
    }
