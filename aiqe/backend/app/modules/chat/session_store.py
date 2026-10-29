"""会话状态持久化：按 session_id 存 AgentScope 的 AgentState

表：chat_sessions (id, user_id, project_id, title, state_json, message_count, created_at, updated_at)

- `state_json` 是 AgentScope `AgentState` 的 JSON（对话上下文 / 摘要 / 工具上下文）
- 会话按 (session_id, user_id) 隔离：别的用户拿同一个 session_id 也读不到
"""
import json
import time
import uuid

from agentscope.message import (
    ToolCallBlock,
    ToolCallState,
    ToolResultBlock,
    ToolResultState,
)
from agentscope.state import AgentState
from sqlalchemy import text
from sqlalchemy.orm import Session

# 同一个会话的并发请求要排队，否则后写的状态会把先写的覆盖掉
import asyncio

_locks: dict[str, asyncio.Lock] = {}


# 悬空工具调用的收尾说明（回喂给模型，让它知道这次调用没执行）
_PARKED_TOOL_RESULT = (
    "[系统提示] 该工具调用在上一轮被中断（没有收到人工确认），没有真正执行。"
    "平台当前没有人工确认流程，请换用其他方式继续完成任务。"
)


def close_parked_tool_calls(state: AgentState) -> int:
    """把尾条 assistant 消息里没收尾的工具调用收尾

    背景：AgentScope 在权限判定为 ASK 时会把工具调用停在 `ToolCallState.ASKING`，
    等外部确认。Web 聊天没有人能确认，回复就停在半截；如果把这份状态存回库，
    下一轮 `AgentState.get_awaiting_tool_calls()` 会找到那条记录，
    `_check_incoming_event()` 直接抛
    `ValueError: Agent is waiting for N tool calls ... but received no event.`，
    整个会话从此每一轮都立刻失败。

    这里做两件事（**顺序不能反**）：
    1. `ToolCallBlock.state` 置 `FINISHED` —— 清掉 `get_awaiting_tool_calls()`
       （`ToolCallState` 只有 pending/asking/allowed/submitted/finished，没有 failed）
    2. 追加一条 `ToolResultBlock` —— 只改 state 的话，这条 assistant 消息就带着
       「有 tool_calls 却没有 tool 结果」发给模型，OpenAI 兼容网关会报
       `tool_calls must be followed by tool messages`（HTTP 400），
       等于把「挂死」换成「400」，问题没解决。

    AgentScope 自己的 `Agent._close_unfinished_tool_calls` 也是这个套路。

    **不按智能体名过滤**：`get_awaiting_tool_calls()` 是按名字查的（换个智能体就不抛
    ValueError 了），但「消息结构坏了」跟名字无关 —— 尾条 assistant 消息里任何
    没有对应结果的工具调用都要收。

    Args:
        state: 要收尾的会话状态（就地修改）

    Returns:
        收尾的工具调用数量（0 = 没有悬空的调用）
    """
    if not state.context:
        return 0
    last_msg = state.context[-1]
    if last_msg.role != "assistant":
        return 0

    result_ids = {b.id for b in last_msg.get_content_blocks("tool_result")}
    closed = 0
    for block in last_msg.get_content_blocks("tool_call"):
        if block.id in result_ids:
            continue  # 已经有结果了，不用管
        block.state = ToolCallState.FINISHED
        last_msg.content.append(
            ToolResultBlock(
                id=block.id,
                name=block.name,
                output=_PARKED_TOOL_RESULT,
                state=ToolResultState.INTERRUPTED,
            ),
        )
        result_ids.add(block.id)
        closed += 1
    return closed


def new_session_id() -> str:
    """生成一个 session_id（32 位 hex，和平台其它 id 长度一致）"""
    return uuid.uuid4().hex


def get_lock(session_id: str) -> asyncio.Lock:
    """取某个会话的并发锁"""
    lock = _locks.get(session_id)
    if lock is None:
        lock = asyncio.Lock()
        _locks[session_id] = lock
    return lock


def load_state(db: Session, session_id: str, user_id: str) -> AgentState | None:
    """读取会话的 AgentState；不存在或读不出来返回 None

    读出来之后立刻把**悬空的工具调用收尾**（见 `close_parked_tool_calls`）——
    库里可能还留着改权限之前写下的脏数据，不收的话下一轮直接抛 ValueError。
    """
    if not session_id:
        return None
    row = db.execute(
        text("""
            SELECT state_json FROM chat_sessions
            WHERE id = :sid AND user_id = :uid
        """),
        {"sid": session_id, "uid": user_id},
    ).first()
    if not row:
        return None
    try:
        state = AgentState.model_validate(json.loads(row[0]))
    except Exception:  # noqa: BLE001 - 状态损坏时当作新会话，不让整轮对话挂掉
        return None
    close_parked_tool_calls(state)
    return state


def save_state(
    db: Session,
    session_id: str,
    user_id: str,
    state: AgentState,
    project_id: str = "",
    title: str = "",
) -> None:
    """把 AgentState 写回数据库（有则更新，无则插入）

    写之前同样收一次尾 —— 保证**库里永远不会存下悬空的工具调用**。
    """
    now = int(time.time() * 1000)
    close_parked_tool_calls(state)
    payload = state.model_dump_json()
    msg_count = len(state.context)
    db.execute(
        text("""
            INSERT INTO chat_sessions
                (id, user_id, project_id, title, state_json, message_count, created_at, updated_at)
            VALUES
                (:sid, :uid, :pid, :title, :state, :cnt, :ts, :ts)
            ON DUPLICATE KEY UPDATE
                project_id = VALUES(project_id),
                title = IF(VALUES(title) = '', title, VALUES(title)),
                state_json = VALUES(state_json),
                message_count = VALUES(message_count),
                updated_at = VALUES(updated_at)
        """),
        {
            "sid": session_id,
            "uid": user_id,
            "pid": project_id or "",
            "title": title or "",
            "state": payload,
            "cnt": msg_count,
            "ts": now,
        },
    )
    db.commit()


def delete_state(db: Session, session_id: str, user_id: str) -> None:
    """删除会话（前端「新建会话」时调用）"""
    db.execute(
        text("DELETE FROM chat_sessions WHERE id = :sid AND user_id = :uid"),
        {"sid": session_id, "uid": user_id},
    )
    db.commit()
