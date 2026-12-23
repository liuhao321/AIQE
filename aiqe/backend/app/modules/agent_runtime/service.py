"""智能体运行时：把「智能体中心」的一条配置装配成 AgentScope 能用的零件

智能体（`agent_configs` 的一行）= 四件事：

| 配置 | 来自 | 装配成 |
|------|------|--------|
| 绑定的模型 | `model_id` → 模型中心那条配置 | `model_config` dict（交给 `chat.model_factory`） |
| 绑定的 Skill | 名称列表 → `.aiqe/skills/<name>/SKILL.md` | `agentscope.skill.Skill` 列表 |
| 绑定的 MCP | 名称列表 → `.aiqe/mcp/<name>.json` | `agentscope.mcp.MCPClient` 列表 |
| 系统提示词 | `system_prompt` | 一段提示词（没填则用平台的默认提示词） |

本模块**只做装配**，不负责跑对话 —— 跑对话是 `chat` 模块的事。

依赖方向（单向，无环）：

    agent_runtime → agent_center / model_center / skill_center / mcp_center
    chat          → agent_runtime
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from agentscope.mcp import MCPClient
from agentscope.skill import Skill
from sqlalchemy.orm import Session

from app.config import settings
from app.core.exceptions import BizException, NotFound
from app.modules.agent_center import _paths as agent_paths
from app.modules.agent_center import service as agent_service
from app.modules.agent_runtime import mcp as mcp_builder
from app.modules.agent_runtime import skills as skill_builder
from app.modules.model_center import service as model_service
from app.modules.prompt_center import service as prompt_service

logger = logging.getLogger("app.agent_runtime")


@dataclass
class AgentRuntime:
    """一个智能体装配出来的运行时能力"""

    agent_id: str
    """智能体 id（`agent_configs.id`）"""

    name: str
    """智能体名称"""

    system_prompt: str
    """系统提示词（智能体自己的；没填则用平台默认）"""

    model_id: str = ""
    """绑定的模型 id（没绑 = 空串）"""

    model_config: dict | None = None
    """绑定的模型配置（模型中心那条记录；没绑 = None）"""

    skills: list[Skill] = field(default_factory=list)
    """已装配的 Skill"""

    mcp_clients: list[MCPClient] = field(default_factory=list)
    """已装配的 MCP 客户端（STDIO 的已经连上了）"""

    missing_skills: list[str] = field(default_factory=list)
    """绑定了但工作空间里已经不存在的 Skill"""

    missing_mcps: list[str] = field(default_factory=list)
    """绑定了但配置不可用 / 连不上的 MCP"""

    prompts: list[dict] = field(default_factory=list)
    """已装配的任务提示词（提示词中心里的正文：id / name / content）"""

    missing_prompts: list[str] = field(default_factory=list)
    """绑定了但提示词中心里已经没有的提示词"""

    agent_dir: str = ""
    """智能体自己的目录（绝对路径）

    **不是文件工具的根目录** —— 工具的根目录恒为项目工作空间（见 `chat` 模块）。
    这个目录用来**归档对话全文**（`conversation.md` / `messages.json`），
    不同智能体的归档互不干扰。

    取不到（路径不合法 / 项目没配工作空间）→ 空串，调用方不归档。
    """

    @property
    def skill_names(self) -> list[str]:
        """已装配的 Skill 名称"""
        return [s.name for s in self.skills]

    @property
    def mcp_names(self) -> list[str]:
        """已装配的 MCP 客户端名"""
        return [c.name for c in self.mcp_clients]


def resolve_agent(db: Session, agent_id: str, project_id: str) -> dict:
    """读取智能体配置，并校验它属于当前项目

    跨项目访问别人的智能体 id → 按「不存在」处理（404），与 agent_center 保持一致。
    """
    agent = agent_service.get_agent(db, agent_id)
    if agent.get("project_id") != (project_id or ""):
        raise NotFound("智能体不存在")
    return agent


def _resolve_agent_dir(agent: dict, workspace_path: str) -> str:
    """解析智能体自己的目录（绝对路径）

    智能体中心把目录记成「相对项目工作空间」的路径（`.aiqe/agents/agent_<时间戳>`），
    这里拼成绝对路径。路径不合法 / 项目没配工作空间 → 空串（调用方不归档）。
    """
    rel = (agent.get("workspace_path") or "").strip()
    if not rel or not workspace_path:
        return ""
    try:
        return str(agent_paths.resolve_agent_dir(workspace_path, rel))
    except BizException:
        logger.warning(
            "[agent_runtime] 智能体工作空间路径不合法，回退到项目目录：agent=%s path=%s",
            agent.get("name") or agent.get("id"), rel,
        )
        return ""


def resolve_model(db: Session, model_id: str) -> dict | None:
    """取智能体绑定的模型配置

    模型被删了 → 抛业务异常（提示去智能体中心重新绑定），
    不静默回退到别的模型 —— 换了模型等于换了个人，行为不该被悄悄改掉。
    """
    mid = (model_id or "").strip()
    if not mid:
        return None
    try:
        return model_service.resolve_for_chat(db, mid)
    except NotFound as e:
        raise BizException("该智能体绑定的模型已不存在，请到智能体中心重新绑定") from e


async def build_runtime(
    db: Session,
    agent: dict,
    workspace_path: str = "",
) -> AgentRuntime:
    """把智能体配置装配成运行时

    Args:
        db: 数据库会话
        agent: 智能体配置（`resolve_agent` 的结果）
        workspace_path: 项目工作空间目录（Skill / MCP 都在它下面；
            没有工作空间 → 装不了 Skill / MCP，只装配模型和提示词）

    Returns:
        AgentRuntime
    """
    model_id = (agent.get("model") or "").strip()
    model_config = resolve_model(db, model_id)

    system_prompt = (
        (agent.get("system_prompt") or "").strip()
        or settings.AI_AGENT_SYSTEM_PROMPT
    )

    bound_skills = list(agent.get("skills") or [])
    bound_mcps = list(agent.get("mcp") or [])

    agent_dir = _resolve_agent_dir(agent, workspace_path)

    skills: list[Skill] = []
    mcp_clients: list[MCPClient] = []
    missing_skills: list[str] = []
    missing_mcps: list[str] = []

    if bound_skills or bound_mcps:
        if not workspace_path:
            logger.warning(
                "[agent_runtime] 项目没有工作空间，跳过 Skill / MCP 装配：agent=%s",
                agent.get("name") or agent.get("id"),
            )
        else:
            skills, missing_skills = skill_builder.build_skills(
                workspace_path, bound_skills,
            )
            mcp_clients, missing_mcps = await mcp_builder.build_mcp_clients(
                workspace_path, bound_mcps,
            )

    # 绑定的任务提示词：提示词中心里的正文（方法论）
    bound_prompts = agent.get("prompts") or []
    prompts, missing_prompts = prompt_service.load_prompts(db, bound_prompts)

    return AgentRuntime(
        agent_id=agent.get("id") or "",
        name=agent.get("name") or "",
        system_prompt=system_prompt,
        model_id=model_id,
        model_config=model_config,
        skills=skills,
        mcp_clients=mcp_clients,
        missing_skills=missing_skills,
        missing_mcps=missing_mcps,
        prompts=prompts,
        missing_prompts=missing_prompts,
        agent_dir=agent_dir,
    )


async def close_runtime(runtime: AgentRuntime | None) -> None:
    """释放运行时占用的资源（关掉 MCP 客户端）

    必须在对话结束后调用 —— STDIO 的 MCP 会起子进程，不关就一直挂着。
    """
    if runtime is None:
        return
    await mcp_builder.close_clients(runtime.mcp_clients)
