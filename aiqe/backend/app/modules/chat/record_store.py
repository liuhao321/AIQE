"""对话记录归档：把一轮对话的全文落盘到**智能体自己的目录**

与 `session_store.py` 是同一份 `AgentState` 的两个落点：

| 落点 | 存哪 | 干什么用 |
|------|------|----------|
| `session_store` | 数据库 `chat_sessions` | 多轮上下文（下一轮能接上话） |
| `record_store` | 智能体目录下的文件 | 归档：人可读、可 grep 的对话全文 |

目录结构（智能体目录 = `<项目工作空间>/.aiqe/agents/agent_<时间戳>/`）：

    <agent_dir>/
    ├── conversation.md        # 该智能体的全部会话归档（人读）
    ├── messages.json          # 同上（结构化）
    └── sessions/
        └── <session_id>/
            ├── conversation.md   # 单个会话的全文（不会被别的会话覆盖）
            └── messages.json

**为什么按会话分子目录**：同一个智能体可以聊很多段对话，混在一个文件里会互相覆盖。
`sessions/<id>/` 是**权威副本** —— 每轮对话后用 `AgentState.context`
（本来就含完整的多轮上下文）**整体重写**，所以是幂等的，不会重复、也不需要增量追加逻辑。

根目录的两个文件是该智能体**所有会话的合并版**，每次写完某个会话后重新合并生成。

**这个模块不依赖平台其它模块**（路径全部由调用方传进来），所以不会引入循环依赖。
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import datetime
from pathlib import Path

from agentscope.state import AgentState

logger = logging.getLogger("app.chat.records")

# 归档文件名
CONVERSATION_FILE = "conversation.md"
MESSAGES_FILE = "messages.json"
# 按会话分子目录
SESSIONS_DIRNAME = "sessions"

# 工具入参在 Markdown 里最多展示多少字
_TOOL_INPUT_MAX = 300
# 会话 id 规整后最长多少字符
_SESSION_ID_MAX = 64
# 只允许这些字符出现在目录名里
_SESSION_ID_SAFE_RE = re.compile(r"[^0-9A-Za-z_-]")


# ============================================================
# 路径安全
# ============================================================

def safe_session_id(session_id: str) -> str:
    """把客户端传来的 session_id 规整成能安全当目录名的字符串

    `session_id` 是**前端传的**（`ChatReq.session_id` 只限长、不限字符），
    直接拼进路径会被 `../../evil` 之类的值带出智能体目录。

    规则：
    - 只保留 `[0-9A-Za-z_-]`，其余字符换成 `_`
    - 一旦发生过替换，就追加原始值的 sha1 前 8 位
      （否则 `a/b` 和 `a_b` 会撞成同一个目录）
    - 长度截断到 64
    """
    raw = (session_id or "").strip()
    if not raw:
        return "unknown"
    cleaned = _SESSION_ID_SAFE_RE.sub("_", raw)
    if cleaned != raw:
        digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:8]
        cleaned = f"{cleaned}_{digest}"
    return cleaned[:_SESSION_ID_MAX]


def session_dir(agent_dir: str, session_id: str) -> Path:
    """某个会话在智能体目录里的存档目录"""
    return Path(agent_dir) / SESSIONS_DIRNAME / safe_session_id(session_id)


# ============================================================
# 消息提取
# ============================================================

def _text_of(msg) -> str:
    """取消息正文（坏消息不拖垮整份归档）"""
    try:
        return msg.get_text_content() or ""
    except Exception:  # noqa: BLE001 - 单条消息损坏不影响其它消息
        return ""


def _reason_of(msg) -> str:
    """结束原因（枚举 → 文本；没有就空串）"""
    reason = getattr(msg, "finished_reason", None)
    if reason is None:
        return ""
    return str(getattr(reason, "value", None) or reason)


def _usage_of(msg) -> dict:
    """token 用量（没有就空）"""
    usage = getattr(msg, "usage", None)
    if usage is None:
        return {}
    return {
        "inputTokens": int(getattr(usage, "input_tokens", 0) or 0),
        "outputTokens": int(getattr(usage, "output_tokens", 0) or 0),
    }


def _tool_calls_of(msg) -> list[dict]:
    """消息里的工具调用（只记调用，不记结果 —— 结果可能很大）"""
    out: list[dict] = []
    try:
        blocks = msg.get_content_blocks("tool_call")
    except Exception:  # noqa: BLE001 - 取不到就当没有工具调用
        return out
    for block in blocks or []:
        raw_input = getattr(block, "input", None)
        try:
            text = raw_input if isinstance(raw_input, str) else json.dumps(
                raw_input, ensure_ascii=False,
            )
        except (TypeError, ValueError):
            text = str(raw_input)
        out.append({
            "name": getattr(block, "name", "") or "",
            "input": text,
            "state": str(getattr(block, "state", "") or ""),
        })
    return out


def _message_to_dict(msg, index: int, session_id: str) -> dict:
    """一条 Msg → 一条归档记录"""
    return {
        "index": index,
        "sessionId": session_id,
        "id": getattr(msg, "id", "") or "",
        "role": getattr(msg, "role", "") or "",
        "name": getattr(msg, "name", "") or "",
        "content": _text_of(msg),
        "createdAt": getattr(msg, "created_at", "") or "",
        "finishedAt": getattr(msg, "finished_at", "") or "",
        "finishedReason": _reason_of(msg),
        "usage": _usage_of(msg),
        "toolCalls": _tool_calls_of(msg),
    }


def extract_messages(state: AgentState, session_id: str) -> list[dict]:
    """把 AgentState 的上下文还原成归档用的消息列表"""
    context = list(getattr(state, "context", None) or [])
    return [
        _message_to_dict(msg, i, session_id)
        for i, msg in enumerate(context, start=1)
    ]


# ============================================================
# Markdown 渲染
# ============================================================

def _fmt_time(raw: str) -> str:
    """ISO 时间 → `YYYY-MM-DD HH:MM:SS`（认不出来就原样返回）"""
    text = (raw or "").strip()
    if not text:
        return ""
    try:
        return datetime.fromisoformat(text).strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return text


def _role_label(msg: dict) -> str:
    """消息作者的名字（没有就按角色取一个默认名）"""
    name = (msg.get("name") or "").strip()
    if name:
        return name
    return {
        "user": "用户",
        "assistant": "AI 助手",
        "system": "系统",
    }.get(msg.get("role") or "", msg.get("role") or "")


def _render_message(msg: dict) -> list[str]:
    """一条消息 → Markdown 片段"""
    lines = [
        f"### {msg.get('index')}. {_role_label(msg)} · {_fmt_time(msg.get('createdAt') or '')}",
        "",
    ]
    content = (msg.get("content") or "").strip()
    lines.append(content if content else "_(空)_")
    calls = msg.get("toolCalls") or []
    if calls:
        lines.append("")
        for call in calls:
            raw = (call.get("input") or "").strip()
            if len(raw) > _TOOL_INPUT_MAX:
                raw = raw[:_TOOL_INPUT_MAX] + "…"
            lines.append(f"- 工具调用：{call.get('name') or ''}(`{raw}`)")
    usage = msg.get("usage") or {}
    if usage.get("inputTokens") or usage.get("outputTokens"):
        lines.append(
            f"- 用量：输入 {usage.get('inputTokens', 0)} / "
            f"输出 {usage.get('outputTokens', 0)} tokens",
        )
    lines.append("")
    return lines


def _render_header(
    *,
    agent_name: str,
    project_name: str,
    workspace: str,
    agent_dir: str,
    updated_at: str,
    session_id: str = "",
    session_count: int = 0,
    message_count: int = 0,
) -> list[str]:
    """归档文件的头部（说明这份文件是什么）"""
    lines = [
        "# 对话归档",
        "",
        f"- 智能体：{agent_name or '(未命名)'}",
        f"- 项目：{project_name or '(未绑定)'}",
        f"- 工作目录：{workspace or '(未绑定)'}",
        f"- 归档目录：{agent_dir}",
    ]
    if session_id:
        lines.append(f"- 会话 id：{session_id}")
    else:
        lines.append(f"- 会话数：{session_count}")
    lines.append(f"- 消息数：{message_count}")
    lines.append(f"- 更新时间：{updated_at}")
    lines.append("")
    lines.append("---")
    lines.append("")
    return lines


def render_conversation(
    messages: list[dict],
    *,
    agent_name: str = "",
    project_name: str = "",
    workspace: str = "",
    agent_dir: str = "",
    session_id: str = "",
    updated_at: str = "",
) -> str:
    """单个会话的 Markdown 全文"""
    lines = _render_header(
        agent_name=agent_name,
        project_name=project_name,
        workspace=workspace,
        agent_dir=agent_dir,
        updated_at=updated_at,
        session_id=session_id,
        message_count=len(messages),
    )
    for msg in messages:
        lines.extend(_render_message(msg))
    return "\n".join(lines).rstrip() + "\n"


def render_merged_conversation(
    sessions: list[dict],
    *,
    agent_name: str = "",
    project_name: str = "",
    workspace: str = "",
    agent_dir: str = "",
    updated_at: str = "",
) -> str:
    """该智能体全部会话的合并版 Markdown"""
    total = sum(len(s.get("messages") or []) for s in sessions)
    lines = _render_header(
        agent_name=agent_name,
        project_name=project_name,
        workspace=workspace,
        agent_dir=agent_dir,
        updated_at=updated_at,
        session_count=len(sessions),
        message_count=total,
    )
    for one in sessions:
        lines.append(f"## 会话 {one.get('sessionId') or ''} · {_fmt_time(one.get('updatedAt') or '')}")
        lines.append("")
        for msg in one.get("messages") or []:
            lines.extend(_render_message(msg))
    return "\n".join(lines).rstrip() + "\n"


# ============================================================
# 写盘
# ============================================================

def _write_text(path: Path, text: str) -> None:
    """写文本文件（UTF-8 + 统一换行）"""
    path.write_text(text, encoding="utf-8", newline="\n")


def _write_json(path: Path, payload: dict) -> None:
    """写 JSON 文件"""
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _now_text() -> str:
    """当前时间（`YYYY-MM-DD HH:MM:SS`）"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _load_sessions(agent_dir: Path) -> list[dict]:
    """读出该智能体目录下所有会话的归档（按首个消息时间排序）"""
    sessions_root = agent_dir / SESSIONS_DIRNAME
    out: list[dict] = []
    if not sessions_root.is_dir():
        return out
    for child in sessions_root.iterdir():
        meta_file = child / MESSAGES_FILE
        if not meta_file.is_file():
            continue
        try:
            data = json.loads(meta_file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            logger.warning("[chat.records] 会话归档读不出来，跳过：%s（%s）", meta_file, e)
            continue
        if not isinstance(data, dict):
            continue
        out.append(data)

    def _sort_key(item: dict) -> tuple:
        msgs = item.get("messages") or []
        first = (msgs[0].get("createdAt") or "") if msgs else ""
        return (first, item.get("sessionId") or "")

    out.sort(key=_sort_key)
    return out


def _merge_root_files(
    agent_dir: Path,
    *,
    agent_name: str,
    project_id: str,
    project_name: str,
    workspace: str,
    updated_at: str,
) -> None:
    """重建根目录的合并版归档（失败只记日志，不影响单会话副本）"""
    try:
        sessions = _load_sessions(agent_dir)
        merged: list[dict] = []
        summary: list[dict] = []
        for one in sessions:
            msgs = one.get("messages") or []
            merged.extend(msgs)
            summary.append({
                "sessionId": one.get("sessionId") or "",
                "updatedAt": one.get("updatedAt") or "",
                "messageCount": len(msgs),
            })
        payload = {
            "agentName": agent_name,
            "projectId": project_id,
            "projectName": project_name,
            "workspace": workspace,
            "agentDir": str(agent_dir),
            "updatedAt": updated_at,
            "sessionCount": len(sessions),
            "messageCount": len(merged),
            "sessions": summary,
            "messages": merged,
        }
        _write_json(agent_dir / MESSAGES_FILE, payload)
        _write_text(
            agent_dir / CONVERSATION_FILE,
            render_merged_conversation(
                sessions,
                agent_name=agent_name,
                project_name=project_name,
                workspace=workspace,
                agent_dir=str(agent_dir),
                updated_at=updated_at,
            ),
        )
    except Exception:  # noqa: BLE001 - 合并失败不影响已经写好的单会话副本
        logger.exception("[chat.records] 合并归档失败：agent_dir=%s", agent_dir)


def archive_transcript(
    *,
    agent_dir: str,
    session_id: str,
    state: AgentState,
    agent_name: str = "",
    project_id: str = "",
    project_name: str = "",
    workspace: str = "",
) -> dict:
    """把一次会话的对话全文归档到智能体目录

    Args:
        agent_dir: 智能体自己的目录（绝对路径）；空串 → 直接返回，不归档
        session_id: 会话 id（客户端传的，会被规整成安全的目录名）
        state: 本轮的 AgentState（`context` 里是完整的多轮上下文）
        agent_name / project_id / project_name / workspace: 写进文件头的信息

    Returns:
        各文件的绝对路径（`conversation` / `messages` / `session_dir`）

    Raises:
        OSError: 目录建不出来 / 文件写不进去（调用方负责兜住 —— 归档失败不影响对话）
    """
    if not agent_dir:
        return {}

    root = Path(agent_dir)
    sdir = session_dir(str(root), session_id)
    sdir.mkdir(parents=True, exist_ok=True)

    messages = extract_messages(state, session_id)
    updated_at = _now_text()

    payload = {
        "sessionId": session_id,
        "agentName": agent_name,
        "projectId": project_id,
        "projectName": project_name,
        "workspace": workspace,
        "agentDir": str(root),
        "updatedAt": updated_at,
        "messageCount": len(messages),
        "messages": messages,
    }
    _write_json(sdir / MESSAGES_FILE, payload)
    _write_text(
        sdir / CONVERSATION_FILE,
        render_conversation(
            messages,
            agent_name=agent_name,
            project_name=project_name,
            workspace=workspace,
            agent_dir=str(root),
            session_id=session_id,
            updated_at=updated_at,
        ),
    )

    # 根目录的合并版（失败不影响上面已经写好的单会话副本）
    _merge_root_files(
        root,
        agent_name=agent_name,
        project_id=project_id,
        project_name=project_name,
        workspace=workspace,
        updated_at=updated_at,
    )

    logger.info(
        "[chat.records] 对话已归档: agent=%s session=%s 文件数=%s",
        agent_name or "(未命名)", session_id, len(messages),
    )
    return {
        "agent_dir": str(root),
        "session_dir": str(sdir),
        "conversation": str(sdir / CONVERSATION_FILE),
        "messages": str(sdir / MESSAGES_FILE),
    }
