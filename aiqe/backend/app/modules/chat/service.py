"""AI 对话服务：用 AgentScope 的 Agent 跑一轮独立的一问一答"""
import logging

from agentscope.agent import Agent
from agentscope.message import UserMsg
from agentscope.types import ReplyFinishedReason

from app.config import settings
from app.core.exceptions import BizException
from app.modules.chat.model_factory import build_model

logger = logging.getLogger("app.chat")


async def chat(message: str) -> dict:
    """跑一轮对话，返回 {"reply": 回复文本, "model": 实际使用的模型名}

    每次调用都新建 Agent —— AgentScope 里 Agent 的上下文（state）随实例走，
    新建实例就等于每次都是独立的一问一答，不会带上上一轮的历史。
    """
    model = build_model()

    agent = Agent(
        name=settings.AI_AGENT_NAME,
        system_prompt=settings.AI_AGENT_SYSTEM_PROMPT,
        model=model,
    )

    try:
        reply_msg = await agent.reply(UserMsg(name="user", content=message))
    except Exception as exc:  # noqa: BLE001 - 上游任何异常都要转成业务错误
        logger.exception("AgentScope 调用失败: %s", exc)
        raise BizException(f"模型调用失败：{exc}", code=502) from exc

    # 上游报错不一定抛异常，也可能被写进 finished_reason / error
    if reply_msg.finished_reason == ReplyFinishedReason.ERROR:
        detail = _error_detail(reply_msg)
        logger.error("AgentScope 返回错误: %s", detail)
        raise BizException(f"模型调用失败：{detail}", code=502)

    reply = (reply_msg.get_text_content() or "").strip()
    if not reply:
        raise BizException("模型未返回内容", code=502)

    return {"reply": reply, "model": model.model}


def _error_detail(reply_msg) -> str:
    """从 AgentScope 的错误信息里取可读描述"""
    err = getattr(reply_msg, "error", None)
    if err is None:
        return "未知错误"
    message = getattr(err, "message", "") or ""
    err_type = getattr(err, "type", None)
    type_text = str(getattr(err_type, "value", err_type) or "")
    if message and type_text:
        return f"{type_text}: {message}"
    return message or type_text or str(err)
