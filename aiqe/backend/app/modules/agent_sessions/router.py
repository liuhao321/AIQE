"""agent_sessions 模块路由：/api/agent-sessions/*

- POST   /agent-sessions              新建会话（定下智能体 / 类型 / 工作空间）
- GET    /agent-sessions              列出会话（按项目 / 智能体 / 状态过滤）
- GET    /agent-sessions/{id}         会话详情
- GET    /agent-sessions/{id}/messages 会话里的消息（恢复历史对话用）
- POST   /agent-sessions/{id}/stop    停止 / 取消会话
- DELETE /agent-sessions/{id}         删除会话（连同对话上下文）

会话按用户隔离：别人的会话 id 一律按「不存在」处理（404）。
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.agent_sessions import service
from app.modules.agent_sessions.schemas import (
    AgentSessionCreate,
    AgentSessionMessageOut,
    AgentSessionOut,
    AgentSessionStop,
)

router = APIRouter(prefix="/agent-sessions", tags=["agent_sessions"])


@router.post("")
def create_session(
    req: AgentSessionCreate,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """新建会话

    会话创建时就把上下文定下来：关联的智能体、会话类型、工作空间目录。
    之后发消息时带上返回的 `acpSessionId`，就能在这个会话里继续对话。
    """
    item = service.create_session(
        db,
        user["id"],
        projectId,
        req.agent_id,
        req.session_type,
        req.title,
        req.acp_session_id,
    )
    return ok(AgentSessionOut.from_dict(item).model_dump(), message="会话已创建")


@router.get("")
def list_sessions(
    projectId: str = Query("", description="项目 id（留空 = 不过滤）"),
    agentId: str = Query("", description="智能体 id（留空 = 不过滤）"),
    status: str = Query("", description="会话状态（running / stopped；留空 = 不过滤）"),
    limit: int = Query(50, ge=1, le=200, description="返回条数上限"),
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """列出会话（按创建时间倒序）"""
    items = service.list_sessions(db, user["id"], projectId, agentId, status, limit)
    return ok([AgentSessionOut.from_dict(x).model_dump() for x in items])


@router.get("/{session_id}")
def get_session(
    session_id: str,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """会话详情"""
    item = service.get_session(db, user["id"], session_id)
    return ok(AgentSessionOut.from_dict(item).model_dump())


@router.get("/{session_id}/messages")
def list_messages(
    session_id: str,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """会话里的消息（点开历史记录时用它把之前的对话显示出来）"""
    items = service.list_messages(db, user["id"], session_id)
    return ok([AgentSessionMessageOut(**x).model_dump() for x in items])


@router.post("/{session_id}/stop")
def stop_session(
    session_id: str,
    req: AgentSessionStop,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """停止 / 取消会话"""
    item = service.stop_session(db, user["id"], session_id, req.reason)
    return ok(AgentSessionOut.from_dict(item).model_dump(), message="会话已停止")


@router.delete("/{session_id}")
def delete_session(
    session_id: str,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """删除会话（连同它的对话上下文）"""
    service.delete_session(db, user["id"], session_id)
    return ok({"id": session_id}, message="会话已删除")
