"""agent_center 模块业务逻辑

**存储分两处**：

1. 配置 → 数据库表 `agent_configs`

   | 字段 | 说明 |
   |------|------|
   | `id` | 主键（ag + 时间戳） |
   | `name` | 智能体名称（同一项目内唯一） |
   | `description` | 说明 |
   | `system_prompt` | 系统提示词（多行） |
   | `model_id` | 绑定的模型 id（来自「模型中心」，空串 = 不绑定） |
   | `skills` | 绑定的 Skill 名称列表，**JSON 数组字符串** |
   | `mcp_clients` | 绑定的 MCP 名称列表，**JSON 数组字符串** |
   | `workspace_path` | 工作空间相对路径（相对项目工作空间） |
   | `project_id` | 所属项目 |
   | `migration_pending` | 是否待迁移到新的执行引擎（0 = 不需要） |
   | `enabled` | 是否启用 |
   | `engine_code` | 目标执行引擎代码 |
   | `created_at` / `updated_at` | 创建 / 更新时间（毫秒时间戳） |

   例（选了 4 个 Skill、没选 MCP）：

   ```sql
   INSERT INTO agent_configs
     (id, name, description, skills, mcp_clients, workspace_path,
      model_id, project_id, migration_pending, enabled, created_at, updated_at, engine_code)
   VALUES
     ('ag261026222419397', 'PC 测试智能体', '负责PC功能自动化智能体',
      '["aiqe-pc-testpoint", "aiqe-pc-case-generator", "aiqe-pc-record", "aiqe-pc-automation"]',
      '[]', '.aiqe/agents/agent_20261026222419',
      '', 'p261010223049775', 0, 1, 1793024659397, 1793025685724, 'AgentScope');
   ```

2. 工作空间 → 文件系统

       <project.workspace_path>/.aiqe/agents/agent_<时间戳>/

   新增时创建，删除时一并删掉；目录名与智能体名称解耦，改名不影响目录。

安全约定：
- 只读写 `.aiqe/agents/` 目录下的内容，路径越界一律拒绝（见 _paths.resolve_agent_dir）
- 删除先删目录再删记录：目录删不掉就整体失败，记录仍在，用户可重试（状态一致）
- 绑定字段（model_id / skills / mcp_clients）由本模块的增删改整体写回
"""
from __future__ import annotations

import json
import shutil
import time
from datetime import datetime
from typing import Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import BizException, Conflict, NotFound
from app.modules.agent_center import _paths as paths
from app.modules.model_center import service as model_service
from app.modules.project import service as project_service

# 字段长度上限（与 schemas.py 保持一致）
MAX_NAME_LEN = 100
MAX_DESCRIPTION_LEN = 500
MAX_SYSTEM_PROMPT_LEN = 100000

# 绑定项（Skill / MCP）单个名称最大长度、最多绑定个数
MAX_BIND_NAME_LEN = 200
MAX_BIND_COUNT = 200

# 目标执行引擎代码（写进 agent_configs.engine_code）
ENGINE_CODE = "AgentScope"

_SELECT = """
    SELECT id, name, description, system_prompt, model_id, skills, mcp_clients, prompts,
           workspace_path, project_id, migration_pending, enabled, engine_code,
           created_at, updated_at
    FROM agent_configs
"""


# ============================================================
# 内部工具
# ============================================================

def _now_ms() -> int:
    return int(time.time() * 1000)


def _gen_id() -> str:
    """智能体 id（ag + 时间戳 + 毫秒后 3 位）"""
    return "ag" + datetime.now().strftime("%y%m%d%H%M%S") + str(int(time.time() * 1000))[-3:]


def _row_to_dict(row) -> dict:
    d = dict(row._mapping) if not isinstance(row, dict) else dict(row)
    d["skills"] = _parse_list(d.get("skills"))
    # DB 列名是 model_id / mcp_clients，对外（API）统一叫 model / mcp
    d["model"] = d.get("model_id") or ""
    d["mcp"] = _parse_list(d.get("mcp_clients"))
    d["prompts"] = _parse_list(d.get("prompts"))
    d["enabled"] = bool(d.get("enabled"))
    d["migration_pending"] = bool(d.get("migration_pending"))
    d["engine_code"] = d.get("engine_code") or ENGINE_CODE
    return d


def _parse_list(raw) -> list[str]:
    """skills / mcp 字段：JSON 数组字符串 → list[str]（脏数据降级为空列表）"""
    if isinstance(raw, (list, tuple)):
        return [str(x) for x in raw]
    s = (raw or "").strip()
    if not s:
        return []
    try:
        data = json.loads(s)
    except (TypeError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    return [str(x) for x in data]


def _dump_list(values) -> str:
    """list → JSON 数组字符串"""
    return json.dumps([str(v) for v in (values or [])], ensure_ascii=False)


def _normalize_name(raw: str) -> str:
    """规整智能体名称：去首尾空白；空 → 报错"""
    name = (raw or "").strip()
    if not name:
        raise BizException("请输入智能体名称")
    if len(name) > MAX_NAME_LEN:
        raise BizException(f"智能体名称不能超过 {MAX_NAME_LEN} 个字符")
    return name


def _clean_bind_names(values) -> list[str]:
    """绑定项名称列表规整：去空白 / 剔空 / 去重 / 限长"""
    out: list[str] = []
    seen: set[str] = set()
    for v in values or []:
        s = str(v).strip()
        if not s or s in seen:
            continue
        seen.add(s)
        out.append(s[:MAX_BIND_NAME_LEN])
        if len(out) >= MAX_BIND_COUNT:
            break
    return out


def _model_name_map(db: Session) -> dict[str, str]:
    """模型 id → 名称（模型中心是全局的，这里只读）"""
    return {row["id"]: row["name"] for row in model_service.list_models(db)}


def _resolve_model(db: Session, model_id: str | None) -> str:
    """校验并规整绑定的模型 id（空 = 不绑定；模型不存在 → 报错）"""
    mid = (model_id or "").strip()
    if not mid:
        return ""
    if mid not in _model_name_map(db):
        raise BizException("绑定的模型不存在，请重新选择")
    return mid


# ============================================================
# 项目 / 工作空间
# ============================================================

def resolve_workspace(db: Session, project_id: str) -> str:
    """取项目的绝对工作空间路径（项目不存在 / 没配路径 → 报错）"""
    if not project_id or not project_id.strip():
        raise BizException("必须传入 projectId")
    p = project_service.get_project(db, project_id)
    path = (p.get("workspace_path") or "").strip()
    if not path:
        raise NotFound("项目未配置工作空间路径")
    return path


def assert_project_exists(db: Session, project_id: str) -> dict:
    """校验项目存在（不存在 → 404）。

    列表接口只需要项目存在即可；工作空间路径是新增时才必需的。
    """
    if not project_id or not project_id.strip():
        raise BizException("必须传入 projectId")
    return project_service.get_project(db, project_id)


# ============================================================
# 对外业务
# ============================================================

def _attach_model_names(db: Session, items: list[dict]) -> list[dict]:
    """给智能体补上绑定的模型名称（model id → modelName）

    模型被删了 → modelName 为空串（列表照常显示，不报错）。
    """
    names = _model_name_map(db)
    for it in items:
        it["model_name"] = names.get(it.get("model") or "", "")
    return items


def list_agents(db: Session, project_id: str) -> list[dict]:
    """列出某个项目下的所有智能体（按更新时间倒序）"""
    rows = db.execute(
        text(_SELECT + " WHERE project_id = :p ORDER BY updated_at DESC, created_at DESC"),
        {"p": project_id},
    ).fetchall()
    return _attach_model_names(db, [_row_to_dict(r) for r in rows])


def get_agent(db: Session, agent_id: str) -> dict:
    """按 id 读取单个智能体（不存在 → 404）"""
    row = db.execute(text(_SELECT + " WHERE id = :i"), {"i": agent_id}).first()
    if not row:
        raise NotFound("智能体不存在")
    return _attach_model_names(db, [_row_to_dict(row)])[0]


def create_agent(
    db: Session,
    project_id: str,
    name: str,
    description: str = "",
    system_prompt: str = "",
    model: str = "",
    skills: Optional[list[str]] = None,
    mcp: Optional[list[str]] = None,
    prompts: Optional[list[str]] = None,
) -> dict:
    """新增智能体

    1. 校验名称、查重、校验绑定项
    2. 在 `.aiqe/agents/` 下新建 `agent_<时间戳>/` 工作空间目录
    3. 往 `agent_configs` 插一条记录（含绑定项；不传的绑定项为空）
    """
    workspace_path = resolve_workspace(db, project_id)
    name = _normalize_name(name)
    model_id = _resolve_model(db, model)
    bind_skills = _clean_bind_names(skills)
    bind_mcp = _clean_bind_names(mcp)
    bind_prompts = _clean_bind_names(prompts)

    dup = db.execute(
        text("SELECT 1 FROM agent_configs WHERE project_id = :p AND name = :n LIMIT 1"),
        {"p": project_id, "n": name},
    ).first()
    if dup:
        raise Conflict(f"智能体「{name}」已存在")

    # --- 1) 建工作空间目录 ---
    dir_name = paths.new_agent_dir_name(workspace_path)
    rel_path = paths.agent_rel_path(dir_name)
    agent_dir = paths.resolve_agent_dir(workspace_path, rel_path)
    try:
        agent_dir.mkdir(parents=True, exist_ok=False)
    except OSError as e:
        raise BizException(f"创建智能体工作空间失败：{e}") from e

    # --- 2) 写数据库 ---
    agent_id = _gen_id()
    now = _now_ms()
    try:
        db.execute(
            text("""
                INSERT INTO agent_configs
                    (id, name, description, system_prompt, model_id, skills, mcp_clients,
                     prompts, workspace_path, project_id, migration_pending, enabled,
                     engine_code, created_at, updated_at)
                VALUES
                    (:id, :name, :desc, :sp, :model, :skills, :mcp, :prompts,
                     :wp, :pid, 0, 1, :engine, :ts, :ts)
            """),
            {
                "id": agent_id,
                "name": name,
                "desc": (description or "").strip()[:MAX_DESCRIPTION_LEN],
                "sp": (system_prompt or "")[:MAX_SYSTEM_PROMPT_LEN],
                "model": model_id,
                "skills": _dump_list(bind_skills),
                "mcp": _dump_list(bind_mcp),
                "prompts": _dump_list(bind_prompts),
                "wp": rel_path,
                "pid": project_id,
                "engine": ENGINE_CODE,
                "ts": now,
            },
        )
        db.commit()
    except Exception as e:
        db.rollback()
        # 入库失败 → 把刚建的目录清掉，不留垃圾目录
        shutil.rmtree(agent_dir, ignore_errors=True)
        raise BizException(f"创建智能体失败：{e}") from e

    return get_agent(db, agent_id)


def update_agent(
    db: Session,
    agent_id: str,
    name: Optional[str] = None,
    description: Optional[str] = None,
    system_prompt: Optional[str] = None,
    model: Optional[str] = None,
    skills: Optional[list[str]] = None,
    mcp: Optional[list[str]] = None,
    prompts: Optional[list[str]] = None,
) -> dict:
    """编辑智能体

    - 传了 name / description / system_prompt / model / skills / mcp 才改对应字段
      （None = 不改；空串 / 空列表 = 清空）
    - 绑定项一起写回（model_id 存模型 id，skills / mcp_clients 存名称列表的 JSON 数组）
    - **enabled / workspace_path / engine_code / migration_pending 一律不动**
      （工作空间目录与名称解耦，改名不影响目录）
    """
    current = get_agent(db, agent_id)

    sets: list[str] = []
    params: dict = {"id": agent_id, "ts": _now_ms()}

    if name is not None:
        new_name = _normalize_name(name)
        if new_name != current["name"]:
            dup = db.execute(
                text(
                    "SELECT 1 FROM agent_configs "
                    "WHERE project_id = :p AND name = :n AND id != :i LIMIT 1"
                ),
                {"p": current["project_id"], "n": new_name, "i": agent_id},
            ).first()
            if dup:
                raise Conflict(f"智能体「{new_name}」已存在")
            sets.append("name = :name")
            params["name"] = new_name

    if description is not None:
        sets.append("description = :desc")
        params["desc"] = description.strip()[:MAX_DESCRIPTION_LEN]

    if system_prompt is not None:
        sets.append("system_prompt = :sp")
        params["sp"] = system_prompt[:MAX_SYSTEM_PROMPT_LEN]

    if model is not None:
        sets.append("model_id = :model")
        params["model"] = _resolve_model(db, model)

    if skills is not None:
        sets.append("skills = :skills")
        params["skills"] = _dump_list(_clean_bind_names(skills))

    if mcp is not None:
        sets.append("mcp_clients = :mcp")
        params["mcp"] = _dump_list(_clean_bind_names(mcp))

    if prompts is not None:
        sets.append("prompts = :prompts")
        params["prompts"] = _dump_list(_clean_bind_names(prompts))

    if not sets:
        return current

    sets.append("updated_at = :ts")
    db.execute(text(f"UPDATE agent_configs SET {', '.join(sets)} WHERE id = :id"), params)
    db.commit()
    return get_agent(db, agent_id)


def delete_agent(db: Session, agent_id: str) -> dict:
    """删除智能体：先删工作空间目录，再删数据库记录

    先删目录是为了状态一致：目录删不掉（文件被占用等）就直接失败，
    记录还在，用户可以重试；不会出现「记录没了但目录还在」的中间态。
    """
    current = get_agent(db, agent_id)

    rel_path = current.get("workspace_path") or ""
    if rel_path:
        try:
            workspace_path = resolve_workspace(db, current["project_id"])
            target = paths.resolve_agent_dir(workspace_path, rel_path)
        except (BizException, NotFound):
            # 项目被删 / 路径非法 → 目录没法定位，只删记录（不影响主流程）
            target = None
        if target is not None and target.exists():
            try:
                shutil.rmtree(target)
            except OSError as e:
                raise BizException(f"删除智能体工作空间失败：{e}") from e

    db.execute(text("DELETE FROM agent_configs WHERE id = :i"), {"i": agent_id})
    db.commit()
    return current
