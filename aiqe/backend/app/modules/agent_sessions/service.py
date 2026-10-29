"""智能体会话：会话记录的增删查 + 会话消息读取

**会话记录 = 一次对话的上下文说明**（表 `agent_sessions`）：

| 字段 | 说明 |
|------|------|
| `id` | 会话记录 id |
| `user_id` | 归属用户（会话按用户隔离，别人拿 id 也读不到） |
| `project_id` | 所属项目 |
| `agent_id` | 关联的智能体（空串 = 默认对话） |
| `session_type` | 会话类型（如 WEB界面分析） |
| `title` | 会话标题（默认「新会话」） |
| `acp_session_id` | AgentScope 会话 id —— 对话上下文按它存取（`chat_sessions.id`） |
| `cwd` | 会话的工作空间目录：**恒为项目工作空间**（文件工具的根目录） |
| `status` | `running`（进行中）/ `stopped`（已停止） |
| `stop_reason` | 停止原因 |
| `cancelled_at` | 停止时间 |
| `created_at` / `updated_at` | 毫秒时间戳 |

**为什么要有这张表**：对话上下文（AgentState）存在 `chat_sessions` 里，只有一串 id，
看不出「这次对话属于哪个智能体、在哪个目录跑的、是什么类型的会话」。
补上这张表后，历史列表能按项目 / 智能体 / 时间过滤，也能把会话恢复回原来的工作空间。

**工作目录 vs 归档目录**：
- `cwd` = 项目工作空间 —— 选了智能体也一样（智能体带的是能力，不是工作目录）
- 归档目录（**计算值，不入库**，字段名 `record_dir`）= 选了智能体时是
  `<项目工作空间>/.aiqe/agents/agent_<时间戳>/`，对话全文落在这里；没选 → 空串

依赖方向（单向，无环）：

    agent_sessions → agent_center / project / chat(只读对话上下文)
"""
from __future__ import annotations

import logging
import re
import time
import uuid
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import BizException, NotFound
from app.modules.agent_center import _paths as agent_paths
from app.modules.agent_center import service as agent_service
from app.modules.chat import session_store as chat_session_store
from app.modules.project import service as project_service

logger = logging.getLogger("app.agent_sessions")

# 会话状态
STATUS_RUNNING = "running"
STATUS_STOPPED = "stopped"

# 默认标题 / 默认会话类型
DEFAULT_TITLE = "新会话"
DEFAULT_SESSION_TYPE = "默认对话"

# 列表一次最多返回多少条
MAX_LIMIT = 200

# AgentScope 会话 id 的格式（uuid4().hex：32 位十六进制）
_ACP_ID_RE = re.compile(r"^[0-9a-f]{32}$")

_SELECT = """
    SELECT id, user_id, project_id, agent_id, session_type, title,
           acp_session_id, cwd, status, stop_reason, cancelled_at,
           created_at, updated_at
    FROM agent_sessions
"""


# ============================================================
# 内部工具
# ============================================================

def _now_ms() -> int:
    return int(time.time() * 1000)


def _gen_id() -> str:
    """会话记录 id（32 位 hex，和平台其它 id 长度一致）"""
    return uuid.uuid4().hex


def _row_to_dict(row) -> dict:
    return dict(row._mapping) if not isinstance(row, dict) else dict(row)


def _agent_name_map(db: Session, agent_ids: list[str]) -> dict[str, str]:
    """agent_id → 智能体名（智能体被删了就没有名字）"""
    ids = [a for a in {x for x in agent_ids if x}]
    if not ids:
        return {}
    placeholders = ", ".join(f":a{i}" for i in range(len(ids)))
    params = {f"a{i}": v for i, v in enumerate(ids)}
    rows = db.execute(
        text(f"SELECT id, name FROM agent_configs WHERE id IN ({placeholders})"),
        params,
    ).fetchall()
    return {r[0]: r[1] for r in rows}


def _attach_agent_names(db: Session, items: list[dict]) -> list[dict]:
    """给会话列表补上智能体名"""
    names = _agent_name_map(db, [it.get("agent_id") or "" for it in items])
    for it in items:
        it["agent_name"] = names.get(it.get("agent_id") or "", "")
    return items


def _project_workspace(db: Session, project_id: str) -> str:
    """项目的工作空间绝对路径（没配路径 → 空串）"""
    project = project_service.get_project(db, project_id)
    raw = (project.get("workspace_path") or "").strip()
    if not raw:
        return ""
    return str(Path(raw).resolve())


def _agent_dir(db: Session, project_id: str, agent_id: str) -> str:
    """智能体自己的目录（绝对路径）—— 对话全文的归档位置

    智能体不存在 / 不属于当前项目 → 404（与「智能体中心」一致）。
    目录被手工删掉了 → 补建（对话记录要往里写）。
    """
    agent = agent_service.get_agent(db, agent_id)
    if agent.get("project_id") != project_id:
        raise NotFound("智能体不存在")

    rel = (agent.get("workspace_path") or "").strip()
    workspace_path = _project_workspace(db, project_id)
    if not rel or not workspace_path:
        return ""

    try:
        target = agent_paths.resolve_agent_dir(workspace_path, rel)
    except BizException:
        logger.warning(
            "[agent_sessions] 智能体工作空间路径不合法，跳过：agent=%s path=%s",
            agent.get("name") or agent_id, rel,
        )
        return ""

    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise BizException(f"智能体工作空间不可用：{e}") from e
    return str(target)


def _resolve_record_dir(workspace_path: str, rel_path: str, agent_id: str = "") -> str:
    """相对路径 → 归档目录绝对路径（路径不合法 → 空串）"""
    if not rel_path or not workspace_path:
        return ""
    try:
        return str(agent_paths.resolve_agent_dir(workspace_path, rel_path))
    except BizException:
        logger.warning(
            "[agent_sessions] 智能体归档路径不合法，跳过：agent=%s path=%s",
            agent_id or "(未命名)", rel_path,
        )
        return ""


def _attach_record_dirs(db: Session, items: list[dict]) -> list[dict]:
    """给会话列表补上归档目录（计算值，不入库）

    归档目录 = 智能体自己的目录（`<项目工作空间>/.aiqe/agents/agent_<时间戳>/`），
    没选智能体 → 空串。
    """
    if not items:
        return items

    # 智能体 id → 相对目录（一次查完）
    agent_ids = {it.get("agent_id") or "" for it in items}
    agent_ids.discard("")
    rel_map: dict[str, str] = {}
    if agent_ids:
        keys = list(agent_ids)
        placeholders = ", ".join(f":a{i}" for i in range(len(keys)))
        params = {f"a{i}": v for i, v in enumerate(keys)}
        rows = db.execute(
            text(f"SELECT id, workspace_path FROM agent_configs WHERE id IN ({placeholders})"),
            params,
        ).fetchall()
        rel_map = {r[0]: (r[1] or "").strip() for r in rows}

    # 项目 id → 工作空间（一次查完）
    ws_map: dict[str, str] = {}
    for pid in {it.get("project_id") or "" for it in items}:
        if not pid or pid in ws_map:
            continue
        try:
            ws_map[pid] = _project_workspace(db, pid)
        except BizException:
            ws_map[pid] = ""

    for it in items:
        agent_id = it.get("agent_id") or ""
        it["record_dir"] = _resolve_record_dir(
            ws_map.get(it.get("project_id") or "", ""),
            rel_map.get(agent_id, ""),
            agent_id,
        )
    return items


# ============================================================
# 对外业务
# ============================================================

def create_session(
    db: Session,
    user_id: str,
    project_id: str,
    agent_id: str = "",
    session_type: str = "",
    title: str = "",
    acp_session_id: str = "",
) -> dict:
    """新建会话记录

    会话的上下文在这里一次定清：
    - `agent_id`：选了哪个智能体（空串 = 默认对话）
    - `acp_session_id`：对话上下文用的 id（后续发消息带上它就能接上上下文）
    - `cwd`：工作空间目录 —— **恒为项目工作空间**（文件工具的根目录）
    - `record_dir`：归档目录 —— 选了智能体就是它自己的目录，没选就是空串
    - `status`：running

    `acp_session_id` 传了就用它（把「已经在聊的一段对话」登记成会话记录，
    上下文不断）；不传就新生成一个。
    """
    project_service.get_project(db, project_id)   # 项目不存在 → 404

    agent_id = (agent_id or "").strip()
    session_type = (session_type or "").strip() or DEFAULT_SESSION_TYPE
    title = (title or "").strip() or DEFAULT_TITLE

    acp = (acp_session_id or "").strip()
    if acp and not _ACP_ID_RE.match(acp):
        raise BizException("会话 id 不合法")

    cwd = _project_workspace(db, project_id)
    if agent_id:
        # 顺带校验智能体归属（跨项目 → 404）并把归档目录建出来
        record_dir = _agent_dir(db, project_id, agent_id)
    else:
        record_dir = ""

    now = _now_ms()
    row = {
        "id": _gen_id(),
        "uid": user_id,
        "pid": project_id,
        "ag": agent_id,
        "st": session_type,
        "ti": title,
        "acp": acp or _gen_id(),
        "cwd": cwd,
        "status": STATUS_RUNNING,
        "reason": "",
        "cancelled": None,
        "ts": now,
    }
    db.execute(
        text("""
            INSERT INTO agent_sessions
                (id, user_id, project_id, agent_id, session_type, title,
                 acp_session_id, cwd, status, stop_reason, cancelled_at,
                 created_at, updated_at)
            VALUES
                (:id, :uid, :pid, :ag, :st, :ti,
                 :acp, :cwd, :status, :reason, :cancelled,
                 :ts, :ts)
        """),
        row,
    )
    db.commit()

    logger.info(
        "[agent_sessions] 新建会话: id=%s agent=%s type=%s cwd=%s",
        row["id"], agent_id or "(默认对话)", session_type, cwd or "(无)",
    )
    return get_session(db, user_id, row["id"])


def list_sessions(
    db: Session,
    user_id: str,
    project_id: str = "",
    agent_id: str = "",
    status: str = "",
    limit: int = 50,
) -> list[dict]:
    """列出会话（按创建时间倒序）

    过滤条件：项目 / 智能体 / 状态。`agent_id` 为空串时**不过滤**（不是「只要默认对话」）。
    """
    sql = _SELECT + " WHERE user_id = :uid"
    params: dict = {"uid": user_id}

    if project_id:
        sql += " AND project_id = :pid"
        params["pid"] = project_id
    if agent_id:
        sql += " AND agent_id = :ag"
        params["ag"] = agent_id
    if status:
        sql += " AND status = :st"
        params["st"] = status

    sql += " ORDER BY created_at DESC, id DESC LIMIT :lim"
    params["lim"] = max(1, min(int(limit or 50), MAX_LIMIT))

    rows = db.execute(text(sql), params).fetchall()
    items = _attach_agent_names(db, [_row_to_dict(r) for r in rows])
    return _attach_record_dirs(db, items)


def get_session(db: Session, user_id: str, session_id: str) -> dict:
    """读取单个会话（不存在 / 不是当前用户的 → 404）"""
    row = db.execute(
        text(_SELECT + " WHERE id = :i AND user_id = :u"),
        {"i": session_id, "u": user_id},
    ).first()
    if not row:
        raise NotFound("会话不存在")
    item = _row_to_dict(row)
    return _attach_record_dirs(db, _attach_agent_names(db, [item]))[0]


def stop_session(
    db: Session,
    user_id: str,
    session_id: str,
    reason: str = "用户停止",
) -> dict:
    """停止 / 取消会话

    状态改成 `stopped`，记下停止原因和停止时间。
    对话上下文保留（历史里还能看到之前聊了什么）。
    """
    current = get_session(db, user_id, session_id)
    if current.get("status") == STATUS_STOPPED:
        return current

    now = _now_ms()
    db.execute(
        text("""
            UPDATE agent_sessions
            SET status = :st, stop_reason = :r, cancelled_at = :ts, updated_at = :ts
            WHERE id = :i AND user_id = :u
        """),
        {
            "st": STATUS_STOPPED,
            "r": (reason or "用户停止")[:200],
            "ts": now,
            "i": session_id,
            "u": user_id,
        },
    )
    db.commit()
    logger.info(
        "[agent_sessions] 停止会话: id=%s reason=%s",
        session_id, (reason or "用户停止")[:200],
    )
    return get_session(db, user_id, session_id)


def delete_session(db: Session, user_id: str, session_id: str) -> dict:
    """删除会话记录（连同它的对话上下文）

    **不删归档文件** —— 智能体目录下的 `conversation.md` / `messages.json`
    是「说过什么」的持久记录，需要清理的话由用户自己删目录。
    """
    current = get_session(db, user_id, session_id)
    db.execute(
        text("DELETE FROM agent_sessions WHERE id = :i AND user_id = :u"),
        {"i": session_id, "u": user_id},
    )
    db.commit()
    # 对话上下文一起清掉（不留孤儿数据）
    chat_session_store.delete_state(db, current.get("acp_session_id") or "", user_id)
    return current


def list_messages(db: Session, user_id: str, session_id: str) -> list[dict]:
    """读出会话里的消息（从 AgentScope 的对话上下文还原）

    用来在「历史记录」里点开一个会话时，把之前聊的内容显示出来。
    """
    record = get_session(db, user_id, session_id)
    state = chat_session_store.load_state(
        db, record.get("acp_session_id") or "", user_id,
    )
    if state is None:
        return []

    out: list[dict] = []
    for msg in state.context:
        role = getattr(msg, "role", "") or ""
        try:
            content = msg.get_text_content() or ""
        except Exception:  # noqa: BLE001 - 单条消息坏了不影响其它消息
            content = ""
        out.append({
            "role": role,
            "name": getattr(msg, "name", "") or "",
            "content": content,
        })
    return out
