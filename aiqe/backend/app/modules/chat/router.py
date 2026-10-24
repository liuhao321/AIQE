"""chat 模块路由：/api/chat/*

- POST /chat    AI 对话：接收一句话，返回 AgentScope Agent 的回复

说明：本期不做流式输出、不做会话状态，每次都是独立的一问一答。
"""
from fastapi import APIRouter, Depends

from app.common.response import ok
from app.core.deps import get_current_user
from app.modules.chat import service
from app.modules.chat.schemas import ChatReq

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("")
async def chat(req: ChatReq, _user: dict = Depends(get_current_user)):
    """AI 对话

    请求：{"message": "用户说的话"}

    返回：
      {
        "reply": "Agent 回复的内容",
        "model": "实际使用的模型名"
      }
    """
    result = await service.chat(req.message)
    return ok(result, message="回复成功")
