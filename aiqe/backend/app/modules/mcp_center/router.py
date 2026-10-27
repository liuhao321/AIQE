"""mcp_center 模块路由：/api/mcps/*

- GET    /mcps             列表（当前项目 .aiqe/mcp 下的所有 MCP）
- GET    /mcps/stats       统计（总数 + 按类型分布）
- GET    /mcps/{name}      详情（完整配置，详情页回显用）
- POST   /mcps             新增（新建 <name>.json）
- PUT    /mcps/{name}      保存（写回 <name>.json；改名时配置文件跟着改名）
- DELETE /mcps/{name}      删除（删掉 <name>.json）

所有接口都按 projectId 定位「当前项目工作空间」，因此天然是项目隔离的。
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.environment.router import _resolve_workspace
from app.modules.mcp_center import service
from app.modules.mcp_center.schemas import (
    McpCreate,
    McpDetailOut,
    McpOut,
    McpStatsOut,
    McpUpdate,
)

router = APIRouter(prefix="/mcps", tags=["mcp_center"])


@router.get("")
def list_mcps(
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """列出当前项目 .aiqe/mcp 下的所有 MCP"""
    ws = _resolve_workspace(db, projectId)
    return ok([McpOut.from_dict(x).model_dump() for x in service.list_mcps(ws)])


# 注意：/stats 必须声明在 /{name} 之前，否则会被路径参数当成 MCP 名称
@router.get("/stats")
def get_mcp_stats(
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """当前项目的 MCP 统计（总数 + 按类型分布）"""
    ws = _resolve_workspace(db, projectId)
    return ok(McpStatsOut.from_dict(service.get_stats(ws)).model_dump())


@router.get("/{name}")
def get_mcp(
    name: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """读取单个 MCP 的完整配置（详情页回显用）"""
    ws = _resolve_workspace(db, projectId)
    return ok(McpDetailOut.from_dict(service.get_mcp(ws, name)).model_dump())


@router.post("")
def create_mcp(
    req: McpCreate,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """新增 MCP（在 .aiqe/mcp 下新建 <name>.json）"""
    ws = _resolve_workspace(db, projectId)
    item = service.create_mcp(
        ws,
        name=req.name,
        mode=req.mode,
        mtype=req.type,
        command=req.command,
        env=req.env,
        description=req.description,
        content=req.content,
    )
    return ok(McpOut.from_dict(item).model_dump(), message="创建成功")


@router.delete("/{name}")
def delete_mcp(
    name: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """删除 MCP（删掉对应的 JSON 配置文件）"""
    ws = _resolve_workspace(db, projectId)
    service.delete_mcp(ws, name)
    return ok(message="删除成功")


@router.put("/{name}")
def update_mcp(
    name: str,
    req: McpUpdate,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """保存 MCP（把配置写回 JSON 文件；改名时配置文件跟着改名）"""
    ws = _resolve_workspace(db, projectId)
    item = service.update_mcp(
        ws,
        old_name=name,
        name=req.name,
        mtype=req.type,
        command=req.command,
        params=req.params,
        description=req.description,
    )
    return ok(McpOut.from_dict(item).model_dump(), message="已保存")
