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
    prompt_ids: list[str] = Field(
        default_factory=list,
        max_length=20,
        description=(
            "本次对话要启用的任务提示词 id（提示词中心）；"
            "会作为系统提示词注入。智能体自己绑定的提示词也会一起注入"
        ),
    )
    environment_key: str = Field(
        default="",
        max_length=64,
        description=(
            "测试环境标识（AI-环境变量 下的文件夹名，如 Test）。"
            "留空 = 自动选：优先 is_default 的环境，否则用最近更新的"
        ),
    )
    knowledge_paths: list[str] = Field(
        default_factory=list,
        max_length=20,
        description=(
            "选中的知识库文件夹（相对「AI-知识库」根的路径，"
            "空串 = 整个知识库）；为空则不注入知识库"
        ),
    )
