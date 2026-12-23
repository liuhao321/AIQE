"""知识库原件 -> 对象存储（MinIO）同步

**为什么要它**：知识库原件是用户上传的大文件（几百 MB 的 PDF / Word 很常见）。
平台里它有两条用途，两条都得留：

1. **本地副本**（<项目工作空间>/AI-知识库/...）：平台的 AI 是通过 Read 工具读
   **本地文件**的，所以本地副本必须保留，不能改成「只存对象存储」。
2. **对象存储原件**：不占工作空间磁盘；下载走对象存储直链，不经过 API 进程中转；
   同一份原件可被多个项目 / 任务引用。

**对象名约定**（与其它模块保持一致）：

    <projectId>/AI-知识库/<知识库内相对路径>

例如：p261214201056533/AI-知识库/需求文档知识库/需求.md

**索引文件**：<项目工作空间>/.aiqe/knowledge_artifacts.json
（.aiqe/ 是平台内部目录，前端文件树不展示）：

    {
      "version": 1,
      "files": {
        "需求文档知识库/需求.md": {
          "objectName": "p261214201056533/AI-知识库/需求文档知识库/需求.md",
          "size": 12345,
          "updatedAt": 1700000000000
        }
      }
    }

key 是**相对 AI-知识库 根**的路径（统一用 / 分隔）。

**降级**：MinIO 连不上 / 上传失败 / 签名失败 —— 一律不让知识库本身失败：
- 上传失败 -> 不写索引，文件照样在本地（AI 照样能读）；
- 签名失败 -> 下载链接给空串，前端看到「暂无下载链接」。

**链接不落库**：预签名链接会过期，所以索引里**只存对象名**，
链接每次由对象名现算（infra.presigned_url）。
"""
from __future__ import annotations

import json
import logging
import os
import threading
from datetime import timedelta
from pathlib import Path
from typing import Any

from app.common import infra
from app.config import settings

logger = logging.getLogger("app.modules.knowledge.artifacts")

# 平台内部目录（放索引文件；前端文件树不展示）
AIQE_DIR_NAME = ".aiqe"
INDEX_FILE_NAME = "knowledge_artifacts.json"
INDEX_VERSION = 1

# 对象名里的知识库根目录名（与 knowledge.service.KB_ROOT 保持一致）
KB_ROOT_NAME = "AI-知识库"

# 预签名下载链接有效期（秒）
PRESIGN_EXPIRES = 3600

# 索引文件写锁（同进程内串行化读改写）
_lock = threading.Lock()


# ============================================================
# 索引文件
# ============================================================

def index_path(workspace_path: str) -> Path:
    """索引文件路径：<项目工作空间>/.aiqe/knowledge_artifacts.json"""
    return Path(workspace_path) / AIQE_DIR_NAME / INDEX_FILE_NAME


def _empty_index() -> dict[str, Any]:
    return {"version": INDEX_VERSION, "files": {}}


def load_index(workspace_path: str) -> dict[str, Any]:
    """读索引；文件不存在 / 损坏都返回空索引（不抛异常）"""
    p = index_path(workspace_path)
    try:
        raw = p.read_text(encoding="utf-8")
    except OSError:
        return _empty_index()
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        logger.warning("[knowledge] 索引文件损坏，按空索引处理：%s", p)
        return _empty_index()
    if not isinstance(data, dict):
        return _empty_index()
    if not isinstance(data.get("files"), dict):
        data["files"] = {}
    data.setdefault("version", INDEX_VERSION)
    return data


def save_index(workspace_path: str, data: dict[str, Any]) -> bool:
    """写索引（原子替换）；失败只记日志，不影响主流程"""
    p = index_path(workspace_path)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(str(tmp), str(p))
        return True
    except OSError as exc:
        logger.warning("[knowledge] 写索引文件失败：%s", exc)
        return False


# ============================================================
# 对象名 / 签名链接
# ============================================================

def object_name_for(project_id: str, rel_path: str) -> str:
    """对象名：<projectId>/AI-知识库/<相对路径>"""
    rel = (rel_path or "").replace("\\", "/").strip("/")
    if not project_id or not rel:
        return ""
    return f"{project_id}/{KB_ROOT_NAME}/{rel}"


def presign(object_name: str, expires_seconds: int = PRESIGN_EXPIRES) -> str:
    """现算预签名下载链接；失败返回空串（不抛异常）

    主路径走 infra.presigned_url；它返回空串时再用 MinIO 客户端兜一次
    （客户端要 timedelta 形式的过期时间，两者行为不完全一致）。
    """
    if not object_name:
        return ""
    url = infra.presigned_url(object_name, expires_seconds)
    if url:
        return url
    client = infra.get_minio()
    if client is None:
        return ""
    try:
        return client.presigned_get_object(
            settings.MINIO_BUCKET,
            object_name,
            expires=timedelta(seconds=expires_seconds),
        )
    except Exception as exc:  # noqa: BLE001 - 签名失败就当没链接
        logger.warning("[knowledge] 生成下载链接失败：%s", exc)
        return ""


def download_url_for(
    workspace_path: str, rel_path: str, index: dict[str, Any] | None = None
) -> str:
    """按相对路径取现算的下载链接；没有对象 / 对象存储不可用 -> 空串"""
    idx = index if index is not None else load_index(workspace_path)
    entry = (idx.get("files") or {}).get(rel_path)
    if not isinstance(entry, dict):
        return ""
    return presign(str(entry.get("objectName") or ""))


# ============================================================
# 上传 / 删除
# ============================================================

def upload_artifact(
    workspace_path: str, project_id: str, rel_path: str, local_path: str
) -> str:
    """上传原件到对象存储并登记索引

    返回对象名；**失败返回空串**（不抛异常）—— MinIO 不可用时知识库照常工作，
    只是这份文件没有对象名（列表里也就没有下载链接）。
    """
    obj_name = object_name_for(project_id, rel_path)
    if not obj_name:
        return ""

    uploaded = infra.upload_file(local_path, obj_name)
    if not uploaded:
        logger.info("[knowledge] 原件未上传对象存储（降级：只留本地副本）：%s", obj_name)
        return ""

    try:
        stat = Path(local_path).stat()
        size = stat.st_size
        updated_at = int(stat.st_mtime * 1000)
    except OSError:
        size = 0
        updated_at = 0

    with _lock:
        index = load_index(workspace_path)
        index.setdefault("files", {})[rel_path] = {
            "objectName": uploaded,
            "size": size,
            "updatedAt": updated_at,
        }
        save_index(workspace_path, index)
    return uploaded


def remove_artifact(workspace_path: str, rel_path: str) -> bool:
    """删除文件时同步删对象，避免对象存储堆积

    返回是否真的删掉了对象（对象存储不可用 -> False，不影响本地删除）。
    """
    with _lock:
        index = load_index(workspace_path)
        files = index.get("files") or {}
        entry = files.get(rel_path)
        if isinstance(entry, dict):
            files.pop(rel_path, None)
            save_index(workspace_path, index)

    if not isinstance(entry, dict):
        return False
    obj_name = str(entry.get("objectName") or "")
    if not obj_name:
        return False

    client = infra.get_minio()
    if client is None:
        logger.info("[knowledge] 对象存储不可用，残留对象待清理：%s", obj_name)
        return False
    try:
        client.remove_object(settings.MINIO_BUCKET, obj_name)
        return True
    except Exception as exc:  # noqa: BLE001 - 删对象失败不影响本地删除
        logger.warning("[knowledge] 删除对象失败：%s（%s）", obj_name, exc)
        return False