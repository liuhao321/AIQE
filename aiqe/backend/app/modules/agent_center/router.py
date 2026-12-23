"""agent_center 模块路由：/api/agents/*

- GET    /agents                 列表（当前项目下的所有智能体）
- GET    /agents/{agent_id}      详情
- POST   /agents                 新增（建工作空间目录 + 写 agent_configs）
- PUT    /agents/{agent_id}      编辑（基础字段 + 绑定模型 / Skill / MCP）
- DELETE /agents/{agent_id}      删除（删工作空间目录 + 删记录）

所有接口都带 projectId，智能体按项目隔离：
跨项目访问别人的智能体 id 一律按「不存在」处理。
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.core.exceptions import NotFound
from app.db.session import get_db
from app.modules.agent_center import service
from app.modules.agent_center.schemas import (
    AgentCreate,
    AgentOut,
    AgentUpdate,
)

router = APIRouter(prefix="/agents", tags=["agent_center"])


def _get_scoped(db: Session, agent_id: str, project_id: str) -> dict:
    """取智能体，并校验它属于当前项目（跨项目 → 404）"""
    item = service.get_agent(db, agent_id)
    if item.get("project_id") != project_id:
        raise NotFound("智能体不存在")
    return item


@router.get("")
def list_agents(
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """列出当前项目下的所有智能体"""
    service.assert_project_exists(db, projectId)
    items = service.list_agents(db, projectId)
    return ok([AgentOut.from_dict(x).model_dump() for x in items])


@router.post("")
def create_agent(
    req: AgentCreate,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """新增智能体（建 `.aiqe/agents/agent_<时间戳>/` 目录 + 写数据库）"""
    item = service.create_agent(
        db, projectId, req.name, req.description, req.system_prompt,
        req.model, req.skills, req.mcp, req.prompts,
    )
    return ok(AgentOut.from_dict(item).model_dump(), message="创建成功")


@router.get("/{agent_id}")
def get_agent(
    agent_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """读取单个智能体"""
    item = _get_scoped(db, agent_id, projectId)
    return ok(AgentOut.from_dict(item).model_dump())


@router.put("/{agent_id}")
def update_agent(
    agent_id: str,
    req: AgentUpdate,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """保存智能体（名称 / 说明 / 系统提示词 / 绑定模型 / 绑定 Skill / 绑定 MCP）"""
    _get_scoped(db, agent_id, projectId)
    item = service.update_agent(
        db, agent_id,
        req.name, req.description, req.system_prompt,
        req.model, req.skills, req.mcp, req.prompts,
    )
    return ok(AgentOut.from_dict(item).model_dump(), message="已保存")


@router.delete("/{agent_id}")
def delete_agent(
    agent_id: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """删除智能体（删工作空间目录 + 删数据库记录）"""
    _get_scoped(db, agent_id, projectId)
    service.delete_agent(db, agent_id)
    return ok(message="删除成功")
