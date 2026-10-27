"""AI 对话服务：用 AgentScope 的 Agent 跑一轮

三种能力：
- 一问一答（POST /api/chat）
- 流式返回（POST /api/chat/stream）
- 会话状态：按 session_id 存 AgentState，实现真正的多轮上下文
- 工作区绑定：带上 project_id 时，给 Agent 挂上受限于该项目目录的工具集
- 模型选择：带上 model_id 时用「模型中心」里那条配置；没带就用默认模型
"""
import json
import logging
from pathlib import Path

from agentscope.agent import Agent
from agentscope.event import ReplyEndEvent, TextBlockDeltaEvent
from agentscope.message import UserMsg
from agentscope.state import AgentState
from agentscope.types import ReplyFinishedReason
from sqlalchemy.orm import Session

from app.config import settings
from app.core.exceptions import BizException
from app.db.session import SessionLocal
from app.modules.chat import session_store
from app.modules.chat.model_factory import build_model
from app.modules.chat.workspace import build_toolkit, workspace_instructions

logger = logging.getLogger("app.chat")


def resolve_model_config(db: Session, model_id: str) -> dict | None:
    """按 model_id 取模型中心的配置；没传 id 就取默认模型

    返回 None = 模型中心没有可用模型 → 调用方回退到 backend/.env 的 AI_MODEL_* 配置。
    """
    # 延迟导入：model_center 依赖 db，chat 依赖 model_center，避免模块级循环导入
    from app.modules.model_center import service as model_service

    return model_service.resolve_for_chat(db, model_id)


def _log_model_usage(config: dict | None) -> None:
    """把本次实际使用的模型配置打进日志（**不打 Key**）"""
    if not config:
        logger.info("[chat] 使用模型: 未选择模型中心配置，回退到 backend/.env 的 AI_MODEL_*")
        return
    logger.info(
        "[chat] 使用模型: id=%s name=%s provider=%s model=%s base_url=%s",
        config.get("id"), config.get("name"), config.get("provider"),
        config.get("model_code"), config.get("base_url") or "(默认地址)",
    )


def resolve_workspace(db: Session, project_id: str) -> tuple[str, str]:
    """解析项目 → (项目名, 工作空间目录)

    没传 project_id、项目不存在、工作空间目录不存在时，返回 ("", "")，
    即不给 Agent 挂任何文件工具。
    """
    if not project_id:
        return "", ""
    # 延迟导入避免模块循环
    from app.modules.project import service as project_service

    try:
        project = project_service.get_project(db, project_id)
    except BizException:
        return "", ""
    name = (project.get("name") or "").strip()
    path = (project.get("workspace_path") or "").strip()
    if not path or not Path(path).is_dir():
        return name, ""
    return name, path


def build_agent(
    db: Session,
    session_id: str,
    user_id: str,
    project_id: str,
    stream: bool,
    model_config: dict | None = None,
) -> tuple[Agent, object, AgentState]:
    """组装 Agent：加载会话状态 + 按需挂项目工具

    Args:
        model_config: 模型中心的模型配置；None = 回退到 .env 的 AI_MODEL_* 配置

    Returns:
        (agent, model, state)
    """
    state = session_store.load_state(db, session_id, user_id)
    if state is None:
        state = AgentState(session_id=session_id)

    model = build_model(stream=stream, config=model_config)

    system_prompt = settings.AI_AGENT_SYSTEM_PROMPT
    toolkit = None
    project_name, workspace_path = resolve_workspace(db, project_id)
    if workspace_path:
        enable_bash = bool(settings.AI_ENABLE_BASH_TOOL)
        toolkit = build_toolkit(workspace_path, enable_bash=enable_bash)
        system_prompt += workspace_instructions(project_name, workspace_path, enable_bash)

    agent = Agent(
        name=settings.AI_AGENT_NAME,
        system_prompt=system_prompt,
        model=model,
        toolkit=toolkit,
        state=state,
    )
    return agent, model, state


def _derive_title(state: AgentState) -> str:
    """用第一条用户消息当会话标题"""
    for msg in state.context:
        if msg.role == "user":
            text = (msg.get_text_content() or "").strip().replace("\n", " ")
            return text[:50]
    return ""


async def chat(
    message: str,
    *,
    session_id: str = "",
    user_id: str = "",
    project_id: str = "",
    model_id: str = "",
    db: Session,
) -> dict:
    """跑一轮对话，返回 {"reply", "model", "session_id"}"""
    sid = session_id or session_store.new_session_id()
    model_config = resolve_model_config(db, model_id)
    _log_model_usage(model_config)
    agent, model, state = build_agent(
        db, sid, user_id, project_id, stream=False, model_config=model_config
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

    session_store.save_state(db, sid, user_id, state, project_id, _derive_title(state))
    return {"reply": reply, "model": model.model, "session_id": sid}


async def chat_stream(
    message: str,
    *,
    session_id: str = "",
    user_id: str = "",
    project_id: str = "",
    model_id: str = "",
):
    """SSE 生成器：把 Agent 的回复逐段吐出去

    事件协议（每帧一行 `data: <json>`，以空行分隔）：
      {"type": "start",  "model": "MiniMax-M3", "session_id": "xxx"}
      {"type": "delta",  "content": "增量文本"}
      {"type": "done"}
      {"type": "error",  "message": "错误信息"}
    """
    sid = session_id or session_store.new_session_id()
    # 同一会话的并发请求要排队，否则后写的状态会覆盖先写的
    async with session_store.get_lock(sid):
        db = SessionLocal()
        try:
            model_config = resolve_model_config(db, model_id)
            _log_model_usage(model_config)
            agent, model, state = build_agent(
                db, sid, user_id, project_id, stream=True, model_config=model_config
            )

            yield _sse({"type": "start", "model": model.model, "session_id": sid})

            try:
                async for event in agent.reply_stream(UserMsg(name="user", content=message)):
                    if isinstance(event, TextBlockDeltaEvent):
                        if event.delta:
                            yield _sse({"type": "delta", "content": event.delta})
                    elif isinstance(event, ReplyEndEvent):
                        if event.finished_reason == ReplyFinishedReason.ERROR:
                            yield _sse({"type": "error", "message": _error_detail(event)})
                            return
            except Exception as exc:  # noqa: BLE001 - 上游任何异常都要转成业务错误
                logger.exception("AgentScope 流式调用失败: %s", exc)
                yield _sse({"type": "error", "message": f"模型调用失败：{exc}"})
                return

            # 落库会话状态（下一轮就能接上上下文）
            try:
                session_store.save_state(db, sid, user_id, state, project_id, _derive_title(state))
            except Exception:  # noqa: BLE001 - 存状态失败不影响本次回复
                logger.exception("保存会话状态失败: session=%s", sid)

            yield _sse({"type": "done"})
        finally:
            db.close()


def _sse(payload: dict) -> str:
    """拼一帧 SSE"""
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _error_detail(source) -> str:
    """从 AgentScope 的错误信息里取可读描述

    source 可以是 Msg（finished_reason=error）或 ReplyEndEvent，两者都带 error 字段。
    """
    err = getattr(source, "error", None)
    if err is None:
        return "未知错误"
    message = getattr(err, "message", "") or ""
    err_type = getattr(err, "type", None)
    type_text = str(getattr(err_type, "value", err_type) or "")
    if message and type_text:
        return f"{type_text}: {message}"
    return message or type_text or str(err)
