"""knowledge 模块路由：/api/knowledge/*

- GET    /knowledge/tree     知识库文件夹树（只含目录，左侧树）
- GET    /knowledge/list     当前目录下的条目（目录 + 文件，右侧列表）
- GET    /knowledge/search   全库搜索名称含关键字的文件夹和文件
- POST   /knowledge/mkdir    新建文件夹（body: {parent_path, folder_name}）
- POST   /knowledge/upload   上传文档（multipart: path / overwrite / files）
- DELETE /knowledge/entry    删除文件或空文件夹（?projectId=&path=）

知识库根目录 = <项目工作空间>/AI-知识库/
所以所有接口都要带 projectId（顶栏切换的那个项目）。
"""
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.environment.router import _resolve_workspace
from app.modules.knowledge import service
from app.modules.knowledge.schemas import KnowledgeMkdirIn

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


# ============================================================
# 读取
# ============================================================

@router.get("/tree", response_model=None)
def get_dir_tree(
    projectId: str = Query(..., description="项目 id（决定知识库落在哪个工作空间下）"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """知识库文件夹树（只含目录；文件在右侧列表里看）"""
    ws = _resolve_workspace(db, projectId)
    return ok(service.build_dir_tree(ws))


@router.get("/list", response_model=None)
def list_entries(
    projectId: str = Query(..., description="项目 id"),
    path: str = Query("", description="知识库内的相对目录（空串 = 根目录）"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """列出当前目录下的条目：目录在前、文件在后"""
    ws = _resolve_workspace(db, projectId)
    return ok(service.list_entries(ws, path))


@router.get("/search", response_model=None)
def search_entries(
    projectId: str = Query(..., description="项目 id"),
    keyword: str = Query("", description="名称关键字（文件夹 / 文件名包含匹配，不区分大小写）"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """全库搜索名称含关键字的文件夹和文件（最多返回 200 条）"""
    ws = _resolve_workspace(db, projectId)
    return ok(service.search_entries(ws, keyword))


# ============================================================
# 写入
# ============================================================

@router.post("/mkdir", response_model=None)
def create_folder(
    req: KnowledgeMkdirIn,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """在当前目录下新建一个子文件夹"""
    ws = _resolve_workspace(db, projectId)
    item = service.mkdir(ws, req.parent_path, req.folder_name)
    return ok(item, message="文件夹创建成功")


@router.post("/upload", response_model=None)
async def upload_documents(
    projectId: str = Query(..., description="项目 id"),
    path: str = Form("", description="目标目录（知识库内的相对路径，空串 = 根目录）"),
    overwrite: str = Form("false", description="是否覆盖同名文件（true/false）"),
    files: list[UploadFile] = File(..., description="要上传的文件列表"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """批量上传文档到指定目录

    - 支持多文件
    - 同名冲突默认拒绝（除非 overwrite=true）
    - 单文件 ≤ 20MB
    """
    ws = _resolve_workspace(db, projectId)
    overwrite_flag = (overwrite or "").lower() in ("true", "1", "yes")
    pairs = []
    for f in files:
        data = await f.read()
        pairs.append((f.filename or "", data))
    items = service.upload_files(ws, path, pairs, overwrite=overwrite_flag)
    return ok({"items": items, "count": len(items)}, message=f"已上传 {len(items)} 个文件")


# ============================================================
# 删除
# ============================================================

@router.delete("/entry", response_model=None)
def delete_entry(
    projectId: str = Query(..., description="项目 id"),
    path: str = Query(..., description="知识库内的相对路径"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """删除文件或空文件夹（文件夹必须为空，避免误删整棵子树）"""
    ws = _resolve_workspace(db, projectId)
    item = service.delete_entry(ws, path)
    return ok(item, message="删除成功")
