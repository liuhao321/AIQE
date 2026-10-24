"""workspace 模块路由：/api/workspaces/*

- GET    /workspaces/presets                    获取预置目录模板
- GET    /workspaces/root                       获取工作空间根目录
- GET    /workspaces/{project_id}/scan          扫描项目工作空间下的 1 级 + 2 级目录
- POST   /workspaces/{project_id}/init          手动初始化/补齐项目工作空间预置目录
- GET    /workspaces/{project_id}/tree          递归扫描项目工作空间下的完整文件树
- GET    /workspaces/{project_id}/file          读取项目工作空间内的单个文本文件
- POST   /workspaces/{project_id}/mkdir         新建文件夹
- POST   /workspaces/{project_id}/file          新建文件（无扩展名自动补 .md）
- POST   /workspaces/{project_id}/rename        重命名（dir 或 file）
- POST   /workspaces/{project_id}/move          移动（dir 或 file）
- DELETE /workspaces/{project_id}/item          删除（dir 必须为空；预置禁止）
- PUT    /workspaces/{project_id}/file          保存文本文件内容
- POST   /workspaces/{project_id}/upload        上传文件（multipart/form-data）
- GET    /workspaces/{project_id}/download      下载：文件直返，目录打成 zip
"""
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.common.response import ok
from app.config import settings
from app.core.deps import get_current_user
from app.core.exceptions import BizException
from app.db.session import get_db
from app.modules.project import service as project_service
from app.modules.workspace import service as workspace_service
from app.modules.workspace.presets import get_preset_folders
from app.modules.workspace.schemas import (
    WorkspaceCreateDirIn,
    WorkspaceCreateFileIn,
    WorkspaceMoveIn,
    WorkspaceRenameIn,
    WorkspaceSaveFileIn,
)

router = APIRouter(prefix="/workspaces", tags=["workspace"])


def _get_workspace_path(db: Session, project_id: str) -> str:
    """取项目的工作空间路径（不存在或无路径则抛 BizException / NotFound）"""
    p = project_service.get_project(db, project_id)
    workspace_path = (p.get("workspace_path") or "").strip()
    if not workspace_path:
        raise BizException("项目未配置工作空间路径")
    return workspace_path


@router.get("/presets")
def list_presets(_user: dict = Depends(get_current_user)):
    """获取预置目录模板（前端用于配置展示）"""
    return ok({"presets": get_preset_folders()})


@router.get("/root")
def get_workspace_root(_user: dict = Depends(get_current_user)):
    """获取全局工作空间根目录（前端用于显示"默认位置"）"""
    return ok({"root": str(settings.workspace_root_path)})


@router.get("/{project_id}/scan", response_model=None)
def scan_project_workspace(
    project_id: str,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """扫描指定项目工作空间下的 1 级 + 2 级目录"""
    p = project_service.get_project(db, project_id)
    workspace_path = (p.get("workspace_path") or "").strip()
    if not workspace_path:
        return ok({"workspacePath": "", "exists": False, "firstLevel": []})
    data = workspace_service.scan_workspace(workspace_path)
    return ok(data)


@router.post("/{project_id}/init", response_model=None)
def init_project_workspace(
    project_id: str,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """手动为项目初始化（或补齐）预置工作空间目录

    - 已存在的目录跳过
    - 新建目录返回 created 列表
    """
    workspace_path = _get_workspace_path(db, project_id)
    created = workspace_service.init_workspace(workspace_path)
    return ok({
        "workspacePath": workspace_path,
        "created": created,
        "total": len(get_preset_folders()),
    }, message="初始化完成")


@router.get("/{project_id}/tree", response_model=None)
def get_project_file_tree(
    project_id: str,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
    path: str = Query("", description="工作空间内的相对路径"),
    depth: int = Query(10, ge=1, le=20, description="最大递归深度"),
):
    """递归扫描项目工作空间下的完整文件树

    返回结构：
    {
      "workspacePath": "...",
      "path": "<规范化后的相对路径>",
      "nodes": [
        {
          "name": "...",
          "type": "dir | file",
          "extension": "",
          "parentPath": "",
          "children": [...]
        }
      ]
    }

    安全：拦截 .. 穿越、绝对路径、超出工作空间范围。
    排序：dir 在前、file 在后，同级按中文 collation。
    过滤：以 . 开头的隐藏文件/目录。
    """
    workspace_path = _get_workspace_path(db, project_id)
    try:
        normalized, nodes = workspace_service.build_file_tree(
            workspace_path, path, max_depth=depth
        )
    except BizException:
        raise
    return ok({
        "workspacePath": workspace_path,
        "path": normalized,
        "nodes": nodes,
    })


@router.get("/{project_id}/file", response_model=None)
def read_project_file(
    project_id: str,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
    path: str = Query(..., description="工作空间内的相对路径"),
):
    """读取项目工作空间内的单个文件（仅支持预览用文本/小文件）

    - 路径安全校验（同 /tree）
    - 文件大小 ≤ 256KB（service.MAX_FILE_BYTES）
    - 文本文件以 utf-8 返回；否则以 base64 形式返回（前端可区分）
    """
    workspace_path = _get_workspace_path(db, project_id)
    data = workspace_service.read_project_file(workspace_path, path)
    return ok(data)


# ============================================================
# CRUD：文件夹 / 文件
# ============================================================

@router.post("/{project_id}/mkdir", response_model=None)
def create_directory(
    project_id: str,
    req: WorkspaceCreateDirIn,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """新建文件夹"""
    workspace_path = _get_workspace_path(db, project_id)
    item = workspace_service.mkdir(workspace_path, req.parentPath, req.name)
    return ok(item, message="创建成功")


@router.post("/{project_id}/file", response_model=None)
def create_file(
    project_id: str,
    req: WorkspaceCreateFileIn,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """新建文件

    - name 无扩展名时自动补 .md，并生成默认 Markdown 模板
    - content 为 None 时按 .md 自动套模板；其他类型视为空文件
    """
    workspace_path = _get_workspace_path(db, project_id)
    item = workspace_service.create_file(
        workspace_path, req.parentPath, req.name, req.content
    )
    return ok(item, message="创建成功")


@router.post("/{project_id}/rename", response_model=None)
def rename_item(
    project_id: str,
    req: WorkspaceRenameIn,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """重命名文件夹或文件（newName 含扩展名）"""
    workspace_path = _get_workspace_path(db, project_id)
    item = workspace_service.rename_item(workspace_path, req.path, req.newName)
    return ok(item, message="重命名成功")


@router.post("/{project_id}/move", response_model=None)
def move_item(
    project_id: str,
    req: WorkspaceMoveIn,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """移动文件夹或文件到 target_dir"""
    workspace_path = _get_workspace_path(db, project_id)
    item = workspace_service.move_item(workspace_path, req.path, req.targetDir)
    return ok(item, message="移动成功")


@router.delete("/{project_id}/item", response_model=None)
def delete_item(
    project_id: str,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
    path: str = Query(..., description="工作空间内的相对路径"),
):
    """删除文件或空目录（预置文件夹禁止删）"""
    workspace_path = _get_workspace_path(db, project_id)
    item = workspace_service.delete_item(workspace_path, path)
    return ok(item, message="删除成功")


@router.put("/{project_id}/file", response_model=None)
def save_file(
    project_id: str,
    req: WorkspaceSaveFileIn,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """保存文本文件（覆盖写入 utf-8）"""
    workspace_path = _get_workspace_path(db, project_id)
    item = workspace_service.save_file(workspace_path, req.path, req.content)
    return ok(item, message="保存成功")


@router.post("/{project_id}/upload", response_model=None)
async def upload_files(
    project_id: str,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
    parentPath: str = Form("", description="父目录相对路径"),
    overwrite: str = Form("false", description="是否覆盖同名（true/false）"),
    files: list[UploadFile] = File(..., description="要上传的文件列表"),
):
    """批量上传文件到 parentPath

    - 支持多文件
    - 同名冲突默认拒绝（除非 overwrite=true）
    - 单文件大小限制 20MB（service.MAX_UPLOAD_BYTES）
    """
    workspace_path = _get_workspace_path(db, project_id)
    overwrite_flag = (overwrite or "").lower() in ("true", "1", "yes")
    pairs = []
    for f in files:
        data = await f.read()
        pairs.append((f.filename or "", data))
    items = workspace_service.upload_files(
        workspace_path, parentPath, pairs, overwrite=overwrite_flag
    )
    return ok({"items": items, "count": len(items)}, message=f"已上传 {len(items)} 个文件")


@router.get("/{project_id}/download")
def download_item(
    project_id: str,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
    path: str = Query(..., description="工作空间内的相对路径"),
):
    """下载文件或目录

    - 文件：直接以二进制返回
    - 目录：打成 zip 后返回（文件名 <dirName>.zip）
    - 预置文件夹禁止打包下载
    """
    workspace_path = _get_workspace_path(db, project_id)
    data, filename = workspace_service.make_zip(workspace_path, path)
    # 中文文件名做 RFC 5987 编码（filename*=UTF-8''<encoded>）
    import urllib.parse
    quoted = urllib.parse.quote(filename, safe="")
    headers = {
        "Content-Disposition": f"attachment; filename*=UTF-8''{quoted}",
    }
    return Response(content=data, headers=headers, media_type="application/octet-stream")