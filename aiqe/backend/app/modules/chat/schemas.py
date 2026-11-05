"""chat 模块的 Pydantic schemas（请求模型）"""
from pydantic import BaseModel, Field


class ChatReq(BaseModel):
    """POST /api/chat、POST /api/chat/stream 请求体"""

    message: str = Field(
        ...,
        min_length=1,
        max_length=4000,
        description="用户说的话",
    )
    session_id: str = Field(
        default="",
        max_length=64,
        description="会话 id；为空则新建一个会话（响应里会返回新的 session_id）",
    )
    project_id: str = Field(
        default="",
        max_length=32,
        description="绑定的项目 id；带上后 Agent 可以读写该项目的工作空间",
    )
    model_id: str = Field(
        default="",
        max_length=32,
        description="模型中心的模型配置 id；为空则用默认模型（都没有则回退 .env 配置）",
    )
    agent_id: str = Field(
        default="",
        max_length=64,
        description="智能体 id（来自智能体中心）；为空则走默认对话",
    )
    knowledge_paths: list[str] = Field(
        default_factory=list,
        max_length=20,
        description=(
            "选中的知识库文件夹（相对「AI-知识库」根的路径，"
            "空串 = 整个知识库）；为空则不注入知识库"
        ),
    )
