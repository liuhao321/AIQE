"""chat 模块的 Pydantic schemas（请求模型）"""
from pydantic import BaseModel, Field


class ChatReq(BaseModel):
    """POST /api/chat 请求体"""

    message: str = Field(
        ...,
        min_length=1,
        max_length=4000,
        description="用户说的话",
    )
