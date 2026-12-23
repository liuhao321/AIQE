"""chat 模块路由：/api/chat/*

- POST /chat         AI 对话：接收一句话，返回 AgentScope Agent 的完整回复
- POST /chat/stream  AI 对话（SSE）：逐段返回 Agent 的回复

两个接口都支持：
- session_id：带上的话会接上该会话的上下文（真正的多轮）
- project_id：带上后给 Agent 挂上受限于该项目工作空间的工具
- knowledge_paths：带上选中的知识库文件夹后，路径会追加到用户消息里，
  让 Agent 自己去读那些文件（不向量化 / 不建索引 / 不分块）
"""
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.chat import service
from app.modules.chat import session_store
from app.modules.chat.schemas import ChatReq
from app.modules.project.access import authorize

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("")
async def chat(
    req: ChatReq,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """AI 对话（一次性返回）

    请求：
      {"message": "用户说的话", "session_id": "可选", "project_id": "可选",
       "model_id": "可选", "agent_id": "可选", "knowledge_paths": "可选"}

    返回：
      {
        "reply": "Agent 回复的内容",
        "model": "实际使用的模型名",
        "session_id": "会话 id（后续请求带上它即可多轮）",
        "agent": "本次使用的智能体名（没选智能体则为空串）"
      }
    """
    if req.project_id:
        authorize(db, user, req.project_id, write=True)
    result = await service.chat(
        req.message,
        session_id=req.session_id,
        user_id=user["id"],
        project_id=req.project_id,
        model_id=req.model_id,
        agent_id=req.agent_id,
        prompt_ids=req.prompt_ids,
        environment_key=req.environment_key,
        knowledge_paths=req.knowledge_paths,
        db=db,
    )
    return ok(result, message="回复成功")


@router.post("/stream")
async def chat_stream(
    req: ChatReq,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """AI 对话（SSE 流式返回）

    请求体同上。响应为 `text/event-stream`，每帧一行 `data: <json>`：

      {"type": "start", "model": "MiniMax-M3", "session_id": "xxx", "agent": "接口智能体"}
      {"type": "delta", "content": "增量文本"}
      {"type": "done"}
      {"type": "error", "message": "错误信息"}
    """
    if req.project_id:
        authorize(db, user, req.project_id, write=True)
    return StreamingResponse(
        service.chat_stream(
            req.message,
            session_id=req.session_id,
            user_id=user["id"],
            project_id=req.project_id,
            model_id=req.model_id,
            agent_id=req.agent_id,
            prompt_ids=req.prompt_ids,
            environment_key=req.environment_key,
            knowledge_paths=req.knowledge_paths,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            # 关掉 nginx / 反代层的缓冲，否则 SSE 会被攒成一坨最后一次性吐出
            "X-Accel-Buffering": "no",
        },
    )


@router.delete("/sessions/{session_id}")
def delete_session(
    session_id: str,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """删除会话（前端「新建会话」时调用，清理服务端存的上下文）"""
    session_store.delete_state(db, session_id, user["id"])
    return ok({"session_id": session_id}, message="会话已删除")
