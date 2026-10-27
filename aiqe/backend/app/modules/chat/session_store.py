"""会话状态持久化：按 session_id 存 AgentScope 的 AgentState

表：chat_sessions (id, user_id, project_id, title, state_json, message_count, created_at, updated_at)

- `state_json` 是 AgentScope `AgentState` 的 JSON（对话上下文 / 摘要 / 工具上下文）
- 会话按 (session_id, user_id) 隔离：别的用户拿同一个 session_id 也读不到
"""
import json
import time
import uuid

from agentscope.state import AgentState
from sqlalchemy import text
from sqlalchemy.orm import Session

# 同一个会话的并发请求要排队，否则后写的状态会把先写的覆盖掉
import asyncio

_locks: dict[str, asyncio.Lock] = {}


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
    """读取会话的 AgentState；不存在或读不出来返回 None"""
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
        return AgentState.model_validate(json.loads(row[0]))
    except Exception:  # noqa: BLE001 - 状态损坏时当作新会话，不让整轮对话挂掉
        return None


def save_state(
    db: Session,
    session_id: str,
    user_id: str,
    state: AgentState,
    project_id: str = "",
    title: str = "",
) -> None:
    """把 AgentState 写回数据库（有则更新，无则插入）"""
    now = int(time.time() * 1000)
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
