"""agent_sessions 模块的 Pydantic schemas（请求 / 响应）"""
from pydantic import BaseModel, Field


class AgentSessionCreate(BaseModel):
    """新建会话

    会话上下文在这里就定下来了：
    - 工作空间恒为项目目录（选了智能体也一样）
    - 选了智能体 → 对话全文归档到该智能体自己的目录
    """

    agent_id: str = Field(
        default="",
        max_length=64,
        description="关联的智能体 id（来自智能体中心）；留空 = 默认对话",
    )
    session_type: str = Field(
        default="",
        max_length=50,
        description="会话类型（如 WEB界面分析）；留空用默认值",
    )
    title: str = Field(
        default="",
        max_length=200,
        description="会话标题；留空 = 新会话",
    )
    acp_session_id: str = Field(
        default="",
        max_length=64,
        description=(
            "要登记的 AgentScope 会话 id；留空 = 新建一个。"
            "用于把「已经在聊的一段对话」登记成会话记录（上下文不断）"
        ),
    )


class AgentSessionOut(BaseModel):
    """会话记录（列表项 / 详情）

    - acpSessionId：AgentScope 会话 id，对话上下文按它存取
    - cwd：会话的工作空间目录（= 项目工作空间，文件工具的根目录）
    - recordDir：对话归档目录（智能体自己的目录；没选智能体 = 空串）
    - status：running（进行中）/ stopped（已停止）
    """

    id: str
    userId: str
    projectId: str
    agentId: str
    agentName: str
    sessionType: str
    title: str
    acpSessionId: str
    cwd: str
    recordDir: str
    status: str
    stopReason: str
    cancelledAt: int | None
    createdAt: int
    updatedAt: int

    @classmethod
    def from_dict(cls, d: dict) -> "AgentSessionOut":
        return cls(
            id=d.get("id") or "",
            userId=d.get("user_id") or "",
            projectId=d.get("project_id") or "",
            agentId=d.get("agent_id") or "",
            agentName=d.get("agent_name") or "",
            sessionType=d.get("session_type") or "",
            title=d.get("title") or "",
            acpSessionId=d.get("acp_session_id") or "",
            cwd=d.get("cwd") or "",
            recordDir=d.get("record_dir") or "",
            status=d.get("status") or "",
            stopReason=d.get("stop_reason") or "",
            cancelledAt=d.get("cancelled_at"),
            createdAt=int(d.get("created_at") or 0),
            updatedAt=int(d.get("updated_at") or 0),
        )


class AgentSessionStop(BaseModel):
    """停止 / 取消会话"""

    reason: str = Field(
        default="用户停止",
        max_length=200,
        description="停止原因",
    )


class AgentSessionMessageOut(BaseModel):
    """会话里的一条消息（从 AgentScope 的对话上下文里还原出来的）"""

    role: str = Field(..., description="user / assistant / system")
    name: str = Field("", description="消息来源名")
    content: str = Field("", description="消息正文")
