"""AI 对话服务：用 AgentScope 的 Agent 跑一轮

能力：
- 一问一答（POST /api/chat）
- 流式返回（POST /api/chat/stream）
- 会话状态：按 session_id 存 AgentState，实现真正的多轮上下文
- 工作区绑定：带上 project_id 时，给 Agent 挂上受限于该项目目录的工具集
- 模型选择：带上 model_id 时用「模型中心」里那条配置；没带就用默认模型
- 智能体选择：带上 agent_id 时，按「智能体中心」的配置装配
  （绑定模型 / Skill / MCP / 系统提示词），没带就走默认对话
- 知识库注入：带上 knowledge_paths 时，把选中的知识库文件夹**路径**
  追加到用户消息后面，让智能体自己去读那些文件
  （不向量化 / 不建索引 / 不分块），详见 knowledge_context/SPEC.md
- 斜杠命令：消息开头写 `/技能名`（如 `/生成用例 帮我覆盖登录接口`），
  本轮对话临时装载对应技能（不依赖智能体绑定）
- 对话归档：选了智能体时，把对话全文落盘到该智能体自己的目录
"""
import json
import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from agentscope.agent import Agent
from agentscope.event import (
    ModelCallEndEvent,
    ModelCallStartEvent,
    ReplyEndEvent,
    RequireUserConfirmEvent,
    TextBlockDeltaEvent,
    ToolCallStartEvent,
    ToolResultEndEvent,
    ToolResultStartEvent,
)
from agentscope.message import UserMsg
from agentscope.permission import (
    AdditionalWorkingDirectory,
    PermissionBehavior,
    PermissionMode,
    PermissionRule,
)
from agentscope.skill import Skill
from agentscope.state import AgentState
from agentscope.types import ReplyFinishedReason
from sqlalchemy.orm import Session

from app.common import tool_cli
from app.config import settings
from app.core.exceptions import BizException
from app.db.session import SessionLocal
from app.modules.agent_memory import service as agent_memory
from app.modules.agent_runtime import service as agent_runtime
from app.modules.agent_runtime import skills as skill_builder
from app.modules.chat import record_store, project_tools
from app.modules.chat import session_store
from app.modules.chat.model_factory import build_model
from app.modules.chat.workspace import build_toolkit, workspace_instructions
from app.modules.knowledge_context import service as knowledge_context
from app.modules.env_var import service as env_var_service
from app.modules.environment import service as environment_service
from app.modules.prompt_center import service as prompt_service
from app.modules.record_center import tools as record_tool
from app.modules.collect_task import tools as collect_task_tools
from app.modules.artifact_center import tools as artifact_tools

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


def _log_agent_usage(runtime: agent_runtime.AgentRuntime, model_config: dict | None) -> None:
    """把本次使用的智能体配置打进日志（**不打 Key**）

    用来确认「换智能体 → 加载的能力跟着变」：
    模型 / Skill / MCP / 归档目录都打出来，一眼就能看出是不是换了。
    """
    logger.info(
        "[chat] 使用智能体: id=%s name=%s | 绑定模型=%s | 实际模型=%s | Skill=%s | MCP=%s | 归档目录=%s",
        runtime.agent_id,
        runtime.name,
        runtime.model_id or "(未绑定)",
        (model_config or {}).get("model_code") or "(未知)",
        "、".join(runtime.skill_names) or "(无)",
        "、".join(runtime.mcp_names) or "(无)",
        runtime.agent_dir or "(不归档)",
    )
    if runtime.missing_skills or runtime.missing_mcps:
        logger.warning(
            "[chat] 智能体绑定的资源已失效: skill=%s mcp=%s",
            "、".join(runtime.missing_skills) or "(无)",
            "、".join(runtime.missing_mcps) or "(无)",
        )


def _language_requirement() -> str:
    """拼给 Agent 的语言要求（平台自己追加，放提示词最后）

    为什么要单独追加：智能体自己的 `system_prompt` 是**整个替换**平台默认提示词的
    （见 `prepare_run`），而「用中文回答」原本只写在 `AI_AGENT_SYSTEM_PROMPT` 里 ——
    一选智能体它就被丢掉了，表现为智能体满篇英文。

    `AI_REPLY_LANGUAGE` 留空 = 不强制，由智能体自己的提示词决定。
    """
    language = settings.AI_REPLY_LANGUAGE.strip()
    if not language:
        return ""
    return (
        "\n\n## 语言要求\n"
        f"- **始终使用{language}回复**，"
        "包括开场说明、过程说明、计划、结论，以及工具调用前后的说明文字。\n"
        "- 代码、命令、文件路径、接口名、报错原文等技术标识符保持原样，不要翻译。\n"
        "- 不要用英文写标题、表格或总结。"
    )


def resolve_workspace(db: Session, project_id: str) -> tuple[str, str]:
    """解析项目 → (项目名, 工作空间目录)

    没传 project_id、项目不存在、工作空间目录不存在时，返回 ("", "")，
    即不给 Agent 挂任何文件工具。

    返回的目录是**解析后的绝对路径**（与 `agent_sessions` 那边一致），
    前端显示的「工作目录」三处必须是同一个字符串。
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
    return name, str(Path(path).resolve())


# 消息开头的 /技能命令（如「/生成用例 帮我覆盖登录接口」）：
# 只认「消息开头、连续、以 / 起始的非空白 token」，命令里的技能名不允许再带 /
_SLASH_CMD_RE = re.compile(r"^\s*/([^\s/]+)")


def parse_slash_skills(
    message: str,
    workspace_path: str,
) -> tuple[list[Skill], list[str], str]:
    """解析消息开头的 /技能名 斜杠命令，把对应技能从 Skill 中心装进来

    消息形如 `/skill-a /skill-b 帮我做xxx`：开头的连续 /命令 逐个匹配；
    遇到第一个匹配不上的命令就停 —— 剩余内容原样保留，不当命令处理
    （所以「/etc/hosts 是什么」这类以 / 开头的普通消息不受影响）。

    Returns:
        (skills, loaded, cleaned)
        - skills：装载成功的 AgentScope Skill 列表
        - loaded：装载成功的技能名（写日志 / 系统提示词用）
        - cleaned：去掉已装载命令后的消息正文（实际发给模型的用户消息）
    """
    if not message or not workspace_path:
        return [], [], message

    skills: list[Skill] = []
    loaded: list[str] = []
    rest = message
    while True:
        m = _SLASH_CMD_RE.match(rest)
        if not m:
            break
        built, _missing = skill_builder.build_skills(workspace_path, [m.group(1)])
        if not built:
            break  # 不是技能 → 停止解析，剩下的内容原样保留
        skills.extend(built)
        loaded.append(m.group(1))
        rest = rest[m.end():]
    return skills, loaded, rest.strip()


@dataclass
class PreparedRun:
    """一次对话准备好了的东西"""

    agent: Agent
    """AgentScope 的 Agent"""

    model: object
    """实际使用的 ChatModel"""

    state: AgentState
    """会话状态（多轮上下文）"""

    runtime: agent_runtime.AgentRuntime | None = None
    """智能体运行时（选了智能体时才有；用完要 close）"""

    workspace_root: str = ""
    """本次对话的工作空间目录（文件工具的根目录）

    **恒为项目工作空间** —— 选了智能体也不换（智能体只带能力，不带走工作目录）。
    """

    record_dir: str = ""
    """对话归档目录（绝对路径）

    选了智能体 → 该智能体自己的目录（对话全文落在这里）；
    没选 → 空串（默认对话不归档）。
    """

    memory_dir: str = ""
    """智能体的长期记忆目录（绝对路径）

    选了智能体 → `<智能体工作目录>/Memory`（跨会话共用，见 agent_memory/SPEC.md）；
    没选 → 空串（默认对话没有长期记忆）。
    """

    project_name: str = ""
    """项目名（写进归档文件的头部）"""

    message: str = ""
    """实际发给模型的用户消息（去掉了已装载的 /技能 命令前缀）"""

    loaded_skills: list[str] = field(default_factory=list)
    resources: list[str] = field(default_factory=list)
    """通过 /技能命令 临时装载的技能名（本轮对话生效）"""


def _environment_block(workspace_path: str, environment_key: str) -> str:
    """仅将当前启用环境的变量名提供给会话，值留给执行器解析。

    环境标识为空 → 自动选：优先 is_default 的环境，否则用最近更新的。
    """
    if not workspace_path:
        return ""
    try:
        envs = environment_service.list_environments(workspace_path)
    except Exception:  # noqa: BLE001 - 环境读不到不该影响对话
        return ""
    if not envs:
        return ""
    chosen = ""
    envs = [e for e in envs if e.get("enabled")]
    if not envs:
        return ""
    if environment_key:
        chosen = next(
            (e.get("key") for e in envs if e.get("key") == environment_key),
            "",
        )
        if not chosen:
            return ""
    if not chosen:
        pool = [e for e in envs if e.get("isDefault")] or envs
        chosen = max(pool, key=lambda e: int(e.get("updatedAt") or 0)).get("key") or ""
    if not chosen:
        return ""
    try:
        variables = env_var_service.list_env_vars(workspace_path, chosen)
    except Exception:  # noqa: BLE001
        return ""
    if not variables:
        return ""
    env_name = next(
        (e.get("name") or e.get("key") for e in envs if e.get("key") == chosen),
        chosen,
    )
    lines = [
        f"## 当前测试环境变量（{chosen} / {env_name}）",
        "以下是当前环境的变量引用。需要具体值时由执行器在运行时解析，勿猜测或输出凭据。",
        "",
    ]
    for v in variables:
        key = v.get("key") or ""
        lines.append("- {{" + key + "}}")
    lines += [
        "",
        "用例里直接引用变量名（如 " + next(
            (v.get("key") for v in variables if v.get("key")),
            "TEST_URL",
        ) + "）；测试计划 runner 会用环境变量渲染 {{变量名}} 占位符。",
    ]
    return "\n".join(lines)


def _collect_task_lines(db: Session, project_id: str) -> str:
    """后台采集任务摘要 —— 主对话靠它知道「子任务跑完没有」

    采集是后台任务（见 app/modules/collect_task），主对话不会同步等它，
    所以 AI 必须能一眼看到任务状态，才能回答「采完了吗」。
    """
    from app.modules.collect_task import service as collect_service

    labels = {
        "queued": "排队中",
        "running": "进行中",
        "success": "已完成",
        "failed": "失败",
        "canceled": "已终止",
    }
    try:
        tasks = collect_service.pending_summary(db, project_id)
    except Exception:  # noqa: BLE001 - 任务表还没建好也不能影响对话
        return ""
    if not tasks:
        return ""
    lines = ["（用户问「采完了吗 / 采集结果呢」时看这里；同一批页面不要重复发起采集）"]
    for t in tasks:
        state = labels.get(t.get("status", ""), t.get("status", ""))
        lines.append(
            f"- {t['id']} | {state} | {t.get('progress', 0)}/{t.get('total', 0)} | "
            f"{t.get('module') or ''} | {t.get('message') or ''}"
            + (f" | 产物：{t.get('outputDir')}" if t.get("outputDir") else "")
        )
    return "\n".join(lines)


def _format_prompt_block(item: dict) -> str:
    """把一条提示词包成 system prompt 里的一节"""
    name = (item.get("name") or "").strip() or "任务提示词"
    content = (item.get("content") or "").strip()
    return f"## 任务提示词：{name}\n\n{content}"


async def prepare_run(
    db: Session,
    *,
    session_id: str,
    user_id: str,
    project_id: str,
    stream: bool,
    model_id: str = "",
    agent_id: str = "",
    message: str = "",
    prompt_ids: list[str] | None = None,
    environment_key: str = "",
    knowledge_paths: list[str] | None = None,
) -> PreparedRun:
    """准备一次对话：模型 + Agent + 会话状态（+ 智能体运行时）

    - 传了 `agent_id` → 按「智能体中心」的配置装配：
      绑定模型优先，其次绑定的 Skill / MCP，最后用智能体自己的系统提示词
    - 没传 `agent_id` → 默认对话（请求里的 `model_id` / 模型中心默认模型 + 平台默认提示词）
    - `message` 开头写 `/技能名` → 本轮对话临时装载对应技能
    - 传了 `knowledge_paths` → 把选中的知识库文件夹拼到用户消息后面

    Returns:
        PreparedRun（`message` 字段是实际发给模型的用户消息）
    """
    state = session_store.load_state(db, session_id, user_id)
    if state is None:
        state = AgentState(session_id=session_id)

    project_name, workspace_path = resolve_workspace(db, project_id)
    from app.modules.studio.assets import match_playbook
    rule = match_playbook(db,project_id,message) if workspace_path and not agent_id else None
    if rule:
        agent_id = rule["agent"]
        prompt_ids = list(dict.fromkeys([*(prompt_ids or []),*rule["promptIds"]]))
        knowledge_paths = list(dict.fromkeys([*(knowledge_paths or []),*rule["folders"]]))

    # ---- 权限：无人值守模式（DONT_ASK）----
    # AgentScope 默认的 DEFAULT 模式会把 Write/Edit/Bash 判成 ASK，停在
    # `ToolCallState.ASKING` 等人工确认 —— Web 聊天没人能确认，回复会停在半截，
    # 还会把这份「停住」的状态存进库，下一轮直接抛
    # "Agent is waiting for N tool calls ... but received no event"，整个会话报废。
    #
    # DONT_ASK = 工作区内的写自动放行 + 其余一律 DENY（拒绝原因回喂给模型，
    # 模型能改道）。真正的路径边界仍由 `ProjectBackend.resolve_path` 强制拦截。
    state.permission_context.mode = PermissionMode.DONT_ASK
    if workspace_path:
        # 整体重写：切换项目时不会把上一个项目的工作目录留在放行范围里
        state.permission_context.working_directories = {
            workspace_path: AdditionalWorkingDirectory(
                path=workspace_path, source="session",
            ),
        }
    else:
        state.permission_context.working_directories = {}

    # ---- Bash：开关打开就放行 Bash 工具本身 ----
    # 光把 Bash 工具挂上不够 —— DONT_ASK 下 `aiqe-web-record record <url>`
    # 这种命令既不是只读、也不是文件操作，会落到模式兜底 = DENY，
    # 智能体只会看到「权限被拒绝」。用户显式开了 Bash，就该能真的跑命令。
    #
    # 放行的是**工具级规则**（rule_content=None = 整条放行），
    # 但 AgentScope 的安全检查在 allow 规则**之前**跑，所以下面这些仍然被拒：
    # 危险命令模式、敏感路径、命令替换等注入结构、越界路径。
    if settings.AI_ENABLE_BASH_TOOL:
        state.permission_context.allow_rules["Bash"] = [
            PermissionRule(
                tool_name="Bash",
                rule_content=None,
                behavior=PermissionBehavior.ALLOW,
                source="platform",
            ),
        ]
    else:
        state.permission_context.allow_rules.pop("Bash", None)

    # ---- 消息里的 /技能 命令：本轮对话临时装载（不依赖智能体绑定）----
    slash_skills, slash_loaded, chat_message = parse_slash_skills(message, workspace_path)
    if slash_loaded:
        logger.info("[chat] /命令装载技能: %s", "、".join(slash_loaded))

    # ---- 知识库注入：把选中的知识库文件夹拼到用户消息后面 ----
    # 注入的是**路径**，内容由智能体自己去 Read（不向量化 / 不建索引 / 不分块）。
    # 没勾选知识库时这里是空操作 —— 行为与原来完全一致。
    kb_folders = knowledge_context.resolve_folders(
        workspace_path, list(knowledge_paths or []),
    )
    if kb_folders:
        logger.info(
            "[chat] 注入知识库: %s",
            "、".join(f["name"] for f in kb_folders),
        )
        injection = knowledge_context.build_injection(kb_folders)
        chat_message = f"{chat_message}\n\n{injection}".strip() if chat_message else injection

    # ---- 智能体（可选）----
    runtime = None
    if agent_id:
        agent_cfg = agent_runtime.resolve_agent(db, agent_id, project_id)
        runtime = await agent_runtime.build_runtime(db, agent_cfg, workspace_path)

    # ---- 跨会话长期记忆：<智能体工作目录>/Memory/ ----
    # `runtime.agent_dir` 是建智能体时定死的稳定路径（写在 agent_configs 里），
    # 所以同一个智能体换会话、进程重启，都指向同一个 Memory 目录 ——
    # 这就是「跨会话能记住」的全部机制：本地 Markdown 文件，没有向量库。
    # 没选智能体 → 没有智能体工作目录 → 不装配记忆（默认对话行为不变）。
    memory = agent_memory.bind(
        runtime.agent_dir if runtime is not None else "",
        state,
    )
    if memory.memory_dir:
        logger.info("[chat] 装配长期记忆: dir=%s", memory.memory_dir)

    # ---- 模型：智能体绑定的优先；没绑才用请求里的 model_id / 默认模型 ----
    if runtime is not None and runtime.model_config is not None:
        model_config = runtime.model_config
    else:
        model_config = resolve_model_config(db, model_id)
    _log_model_usage(model_config)
    if runtime is not None:
        _log_agent_usage(runtime, model_config)

    model = build_model(stream=stream, config=model_config)

    # ---- 系统提示词：智能体自己的 > 平台默认；后面再拼工作空间说明 ----
    system_prompt = (
        runtime.system_prompt
        if runtime is not None
        else settings.AI_AGENT_SYSTEM_PROMPT
    )

    # ---- 任务提示词：智能体绑定的 + 本次对话临时选的 ----
    # 提示词是「这类任务怎么做」的方法论，Skill 是「用什么工具/产出什么文件」，
    # 两者互补：提示词注入 system prompt，Skill 由斜杠命令或智能体绑定装载。
    prompt_blocks: list[str] = []
    agent_prompts = list(runtime.prompts) if runtime is not None else []
    picked_prompts: list[dict] = []
    for item in agent_prompts:
        prompt_blocks.append(_format_prompt_block(item))
    if prompt_ids:
        picked_prompts, _missing = prompt_service.load_prompts(db, prompt_ids)
        for item in picked_prompts:
            prompt_blocks.append(_format_prompt_block(item))
    if prompt_blocks:
        system_prompt = system_prompt + "\n\n" + "\n\n".join(prompt_blocks)
        logger.info(
            "[chat] 注入任务提示词 %d 条：%s",
            len(prompt_blocks),
            "、".join(
                (b.get("name") or "?")
                for b in (runtime.prompts if runtime is not None else []) + picked_prompts
            ),
        )

    # 只注入可用的变量引用
    env_block = _environment_block(workspace_path, environment_key)
    if env_block:
        system_prompt = system_prompt + "\n\n" + env_block

    # ---- 工具集：文件工具 + 智能体绑定的 Skill / MCP ----
    # 文件工具的根目录**恒为项目工作空间**：选了智能体也不换 ——
    # 智能体带的是「能力」（模型 / Skill / MCP / 提示词），不是「工作目录」。
    # 智能体自己的目录只用来**归档对话全文**（见 record_store）。
    tool_root = workspace_path

    toolkit = None
    if tool_root:
        enable_bash = bool(settings.AI_ENABLE_BASH_TOOL)
        # 合并技能：智能体绑定的 + 用户 /命令 临时装载的（按名去重，绑定的优先）
        merged: dict[str, Skill] = {}
        if runtime is not None:
            merged.update({s.name: s for s in runtime.skills})
        for s in slash_skills:
            merged.setdefault(s.name, s)
        # 录制工具（功能没开时是空列表）
        record_tools = record_tool.build_tools(tool_root)
        # 后台采集任务工具（长任务丢后台，主对话不被占住）
        collect_tools = collect_task_tools.build_tools(
            tool_root,
            project_id=project_id,
            user_id=user_id,
            agent_id=agent_id,
            session_id=session_id,
        )
        # 产物工具（把文件传对象存储 + 给下载链接）
        artifact_tool_list = artifact_tools.build_tools(tool_root, project_id=project_id)
        business = project_tools.build_tools(tool_root, project_id, user_id)
        if business:
            system_prompt += project_tools.INSTRUCTIONS
        toolkit = build_toolkit(
            tool_root,
            enable_bash=enable_bash,
            skills_or_loaders=list(merged.values()),
            mcps=runtime.mcp_clients if runtime is not None else None,
            extra_tools=list(record_tools) + list(collect_tools) + list(artifact_tool_list) + business,
            # 记忆目录显式放行 —— Read / Write / Edit 三个文件工具
            # 用的是同一个 backend，智能体靠它们在自己的 Memory 目录里
            # 建和改 .md 文件（详见 agent_memory/SPEC.md）
            extra_roots=[memory.memory_dir] if memory.memory_dir else None,
        )
        # MCP 工具也要显式放行：权限规则是**按工具名精确匹配**的，
        # 不加规则的话 DONT_ASK 模式下 MCP 工具全被 DENY
        # （实测 browser_navigate 被拒，智能体只能绕路用 Bash）。
        for client in (runtime.mcp_clients if runtime is not None else []):
            try:
                mcp_tools = await client.list_tools()
            except Exception:  # noqa: BLE001 - 连不上的 MCP 跳过
                continue
            for tool in mcp_tools:
                # list_tools() 返回的 name 已经是完整名（mcp__<client>__<tool>）
                tool_name = tool.name
                state.permission_context.allow_rules.setdefault(tool_name, []).append(
                    PermissionRule(
                        tool_name=tool_name,
                        rule_content=None,
                        behavior=PermissionBehavior.ALLOW,
                        source="platform",
                    )
                )
        system_prompt += workspace_instructions(
            project_name, tool_root, enable_bash, record_tools,
        )
        if slash_loaded:
            system_prompt += (
                "\n\n## 本轮指定的技能\n"
                f"- 用户通过 /命令 指定使用技能：{'、'.join(slash_loaded)}。"
                "请先读取这些技能的完整说明，再严格按技能内容执行本次任务。"
            )
            # 录制类技能的落地方式：抓包用专用工具，界面录制用 Bash
            if any("web-record" in s for s in slash_loaded) and enable_bash:
                web_record = tool_cli.web_record_cmd()
                system_prompt += (
                    f"- {web_record} 是**界面录制**（DOM + 截图）技能："
                    f"用 Bash 执行 `{web_record} record <目标网址>` 启动。"
                    "它会打开浏览器并等你点悬浮球上的 SNAP，是**常驻前台进程** —— "
                    "Bash 工具最长 600 秒，超时会杀掉它，"
                    f"所以要写成 `start \"\" /min {web_record} record <目标网址>` "
                    "后台启动。命令会立刻返回，浏览器窗口照常打开，"
                    "用户在那个窗口里点 SNAP 采集。"
                    "目标网址用户没给就先问，别自己编。"
                    f"\n- 录制会话**全局只能有一个**：启动前先 "
                    f"`{web_record} status --wait 20` 确认没有在跑的会话；"
                    f"已有会话时 `record` 会被直接拒绝（退出码 2），"
                    "**不要反复重启浏览器** —— 每重启一次就多弹一个窗口，"
                    "这是「会话里重复掉起浏览器」的常见原因。"
                    f"\n- **页面上的 SNAP 点不动时用外部触发**："
                    f"`{web_record} snapshot --module <模块> --func <功能点> --desc <描述>`，"
                    "不需要点页面就能采一次（被测系统用原生弹窗 / inert / 焦点陷阱时，"
                    "页面上的面板会点不动，但这条命令照样能拍到弹窗）。"
                    "采完回报输出目录即可（产物落在 AI-信息采集/<模块>/<功能点>/，"
                    "没有时间戳批次层）。"
                    "\n- **自动采集需要用户在面板上授权**：采集命令（snapshot / aiqe-web-cli start / "
                    "MCP 浏览器工具）未授权时返回 reason=not authorized（退出码 3）。"
                    "这时**不要重试、不要换工具或脚本绕过**，正确动作是："
                    "① 没有录制会话就先起一个（aiqe-web-record record <网址>，"
                    "**这一步不需要授权**，因为要让人在面板上操作）；"
                    "② 把「请在浏览器右下角 SNAP 面板点『授权 AI 采集』」明确转达给用户；"
                    "③ 等用户点完（授权 60 分钟有效）再继续采集，不用重启浏览器、不用换工具。"
                    "\n- **手动采集不需要授权**：用户在 SNAP 面板自己填模块/功能、自己点 SNAP 的采集"

                    "\n- **「采集授权」和「网站登录」是两回事，别混在一起**："
                    "  · 采集授权（SNAP 面板点「授权 AI 采集」）= 允许 AI **自己**采集落盘；"
                    "    采集命令返回 reason=not authorized 时，请用户在采集浏览器的 SNAP 面板点授权，"
                    "    **不要重试、不要用 Bash 或换工具绕过**。"
                    "  · 网站登录态（账号密码）= 页面跳到登录页时，调 **browser_request_login**，"
                    "    浏览器会弹出**可见窗口**让用户手动登录，登录态会被记住（后续采集都带着它）；"
                    "    **这一步不需要采集授权**。"
                    "不受限制；授权只管 AI 自己驱动浏览器去采。"
                )
            if any("mitmproxy" in s for s in slash_loaded) and record_tools:
                system_prompt += (
                    f"- {tool_cli.mitmproxy_record_cmd()} 是**抓包录制**技能："
                    "用 StartHttpRecording 工具启动（不要用 Bash 跑命令行 —— "
                    "工具会处理好常驻进程和控制面板地址）；"
                    "启动后把控制面板地址和代理地址告诉用户，"
                    "录完用 StopHttpRecording 停止，再用 InspectHttpRecording 看摘要。"
                )

    # ---- 后台采集任务状态：主对话要知道子任务完成没有 ----
    task_lines = _collect_task_lines(db, project_id)
    if task_lines:
        system_prompt += "\n\n## 当前后台采集任务\n" + task_lines

    # ---- 选了智能体 → 告诉模型对话记录会写在哪儿 ----
    record_dir = runtime.agent_dir if runtime is not None else ""
    if record_dir:
        system_prompt += (
            "\n\n## 对话归档\n"
            f"- 本次会话的完整对话记录会写入目录：{record_dir}\n"
            "- 需要回看之前聊过什么时，可以读取该目录下的 conversation.md"
        )

    # ---- 语言要求：平台自己追加（放在最后，权重最高）----
    # 选了智能体之后，智能体自己的提示词会**整个替换掉**平台默认提示词，
    # 所以「用中文回答」这条如果只写在 AI_AGENT_SYSTEM_PROMPT 里，一选智能体就没了
    # —— 表现为：智能体满篇英文。
    system_prompt += _language_requirement()

    # ---- 长期记忆使用约定：追加在系统提示词末尾 ----
    # 约定内容（frontmatter 字段 / 三段式正文 / MEMORY.md 索引行格式）
    # 见 agent_memory/service.py；中间件自己也会往提示词里注入
    # 一段 AgentScope 官方的 "Auto Memory" 说明。
    system_prompt += memory.instructions

    agent = Agent(
        name=settings.AI_AGENT_NAME,
        system_prompt=system_prompt,
        model=model,
        toolkit=toolkit,
        state=state,
        # 长期记忆中间件：把 MEMORY.md 索引注入提示词，
        # 并在每轮对话里异步挑出相关的记忆文件
        middlewares=[memory.middleware] if memory.middleware else None,
    )
    return PreparedRun(
        agent=agent,
        model=model,
        state=state,
        runtime=runtime,
        workspace_root=tool_root,
        record_dir=record_dir,
        memory_dir=memory.memory_dir,
        project_name=project_name,
        message=chat_message,
        loaded_skills=list(dict.fromkeys([*slash_loaded,*([s.name for s in runtime.skills] if runtime else [])])),
        resources=([f"规则 · {rule['name']}"] if rule else [])+
            ([f"智能体 · {runtime.name}"]+[f"MCP · {n}" for n in runtime.mcp_names] if runtime else [])+
            [f"知识库 · {f['name']}" for f in kb_folders]+
            [f"提示词 · {p['name']}" for p in agent_prompts+picked_prompts],
    )


def _derive_title(state: AgentState) -> str:
    """用第一条用户消息当会话标题"""
    for msg in state.context:
        if msg.role == "user":
            text = (msg.get_text_content() or "").strip().replace("\n", " ")
            return text[:50]
    return ""


# 网关返回的「这个模型没有渠道」错误（one-api / new-api 这类网关的 503）
_NO_CHANNEL_MARKERS = ("model_not_found", "No available channel")

# AgentScope 的「上一轮有工具调用还在等确认」错误
# （agentscope/agent/_agent.py::_check_incoming_event 抛的，不是模型的问题）
_AWAITING_TOOL_CALLS_MARKERS = ("Agent is waiting for", "but received no event")


def _model_error_message(exc: Exception, model_name: str = "") -> str:
    """把模型调用的原始报错翻译成人能看懂的话

    网关最常见的坑：模型没配渠道 → 503 `model_not_found`。
    原始报错是一大坨 JSON，用户既看不懂也不知道该干什么，
    这里换成能直接照着做的提示。
    """
    text = str(exc)
    if any(marker in text for marker in _NO_CHANNEL_MARKERS):
        who = model_name or "该模型"
        return (
            f"模型「{who}」在网关上没有可用通道。"
            "请到「模型中心」换一条可用的模型，或在网关上给该模型配置渠道。"
        )
    if all(marker in text for marker in _AWAITING_TOOL_CALLS_MARKERS):
        # 这不是模型挂了，是上一轮的工具调用停在了「等待人工确认」。
        # session_store 已经在读状态时收过尾，通常不会走到这里；
        # 真走到了，说明状态还没被收干净 —— 说人话，并给出下一步。
        return (
            "上一轮对话有一个工具调用停在了「等待人工确认」，会话没能收尾。"
            "平台已自动跳过该调用；如果仍然报错，请新建一个会话重试。"
        )
    return f"模型调用失败：{text}"


def _archive_run(run: PreparedRun, sid: str, *, project_id: str) -> None:
    """把这次对话的全文归档到智能体目录

    **归档失败绝不影响本次回复** —— 整个调用兜在 try/except 里，
    失败只记日志（对话本身已经成功，不能因为写文件失败就报错）。
    """
    if run.runtime is None or not run.record_dir:
        return
    try:
        record_store.archive_transcript(
            agent_dir=run.record_dir,
            session_id=sid,
            state=run.state,
            agent_name=run.runtime.name,
            project_id=project_id,
            project_name=run.project_name,
            workspace=run.workspace_root,
        )
    except Exception:  # noqa: BLE001 - 归档失败不影响对话
        logger.exception(
            "归档对话全文失败: agent=%s session=%s", run.runtime.name, sid,
        )


async def chat(
    message: str,
    *,
    session_id: str = "",
    user_id: str = "",
    project_id: str = "",
    model_id: str = "",
    agent_id: str = "",
    prompt_ids: list[str] | None = None,
    environment_key: str = "",
    knowledge_paths: list[str] | None = None,
    db: Session,
) -> dict:
    """跑一轮对话，返回 {"reply", "model", "session_id", "agent", "workspace", "record_dir"}"""
    sid = session_id or session_store.new_session_id()
    run = await prepare_run(
        db,
        session_id=sid,
        user_id=user_id,
        project_id=project_id,
        stream=False,
        model_id=model_id,
        agent_id=agent_id,
        message=message,
        prompt_ids=prompt_ids,
        environment_key=environment_key,
        knowledge_paths=knowledge_paths,
    )

    try:
        try:
            reply_msg = await run.agent.reply(UserMsg(name="user", content=run.message or message))
        except Exception as exc:  # noqa: BLE001 - 上游任何异常都要转成业务错误
            logger.exception("AgentScope 调用失败: %s", exc)
            raise BizException(
                _model_error_message(exc, run.model.model), code=502,
            ) from exc

        # 上游报错不一定抛异常，也可能被写进 finished_reason / error
        if reply_msg.finished_reason == ReplyFinishedReason.ERROR:
            detail = _error_detail(reply_msg)
            logger.error("AgentScope 返回错误: %s", detail)
            raise BizException(
                _model_error_message(RuntimeError(detail), run.model.model),
                code=502,
            )

        reply = (reply_msg.get_text_content() or "").strip()
        if not reply:
            raise BizException("模型未返回内容", code=502)
        # 工具调用停在「等待人工确认」时，AgentScope 会返回一句
        # "I'm waiting for your permission..." —— 那不是正常回复，别当成答案返回
        if run.state.has_awaiting_tool_calls(settings.AI_AGENT_NAME):
            logger.warning("[chat] 本轮有工具调用停在等待确认，已按无人值守策略收尾")
            raise BizException(
                "本轮有工具调用需要人工确认，平台已自动跳过，请重新提问。",
                code=502,
            )
    finally:
        # 智能体带的有状态 MCP（STDIO）会起子进程，用完必须关
        await agent_runtime.close_runtime(run.runtime)

    session_store.save_state(
        db, sid, user_id, run.state, project_id, _derive_title(run.state),
    )
    # 归档对话全文（选了智能体才有目录；失败不影响本次回复）
    _archive_run(run, sid, project_id=project_id)
    return {
        "reply": reply,
        "model": run.model.model,
        "session_id": sid,
        "agent": run.runtime.name if run.runtime is not None else "",
        "workspace": run.workspace_root,
        "record_dir": run.record_dir,
    }


def _recording_cli(args: list[str]) -> dict:
    """调录制 CLI 拿 JSON 输出（status / stop）

    录制 CLI 的命令名走 tool_cli（装了新名用新名，只装了旧名自动回退）。
    """
    import shutil
    import subprocess

    from app.common import tool_cli

    cmd = tool_cli.web_record_cmd()
    if not shutil.which(cmd):
        return {}
    try:
        proc = subprocess.run(
            [cmd, *args],
            capture_output=True,
            text=True,
            timeout=20,
            encoding="utf-8",
            errors="replace",
        )
        return json.loads(proc.stdout or "{}")
    except Exception:  # noqa: BLE001 - 收尾失败不该影响对话
        return {}


def _stop_recording_started_after(turn_start: float) -> None:
    """对话被中止（用户点了「停止」）→ 收掉**这一轮**拉起的录制会话

    为什么要收：录制 CLI 是**后台常驻进程**，断开模型流不会让它退出，
    浏览器窗口会一直留着；下一轮模型看到上轮上下文里「录制还没做完」，
    会再拉起一个 —— 用户看到的现象就是「关了又弹」。

    判据：录制会话的启动时间在本轮开始之后 → 认定是这一轮启动的，只收这一个；
    别的会话（或本轮之前）起的录制不动。
    """
    from datetime import datetime

    info = _recording_cli(["status"])
    if not info.get("running"):
        return
    started = str(info.get("startedAt") or "")
    try:
        ts = datetime.fromisoformat(started).timestamp()
    except ValueError:
        ts = 0.0
    if ts < turn_start - 5:
        return
    logger.info(
        "[chat] 对话被中止，收掉本轮拉起的录制会话（pid=%s batch=%s）",
        info.get("pid"), info.get("batchId"),
    )
    _recording_cli(["stop"])


async def chat_stream(
    message: str,
    *,
    session_id: str = "",
    user_id: str = "",
    project_id: str = "",
    model_id: str = "",
    agent_id: str = "",
    prompt_ids: list[str] | None = None,
    environment_key: str = "",
    knowledge_paths: list[str] | None = None,
):
    """SSE 生成器：把 Agent 的回复逐段吐出去

    事件协议（每帧一行 `data: <json>`，以空行分隔）：
      {"type": "start",  "model": "MiniMax-M3", "session_id": "xxx", "agent": "接口智能体",
                          "skills": ["生成用例"],  ← 通过 /命令 装载的技能（可为空数组）
                          "workspace": "D:/.../项目目录",       ← 工作目录（文件工具根目录）
                          "record_dir": "D:/.../.aiqe/agents/agent_xxx"}  ← 对话归档目录
      {"type": "delta",  "content": "增量文本"}
      {"type": "model",  "phase": "start" | "end"}          ← 模型思考阶段
      {"type": "tool",   "phase": "start" | "end",           ← 工具执行进度
                      "id": "工具调用 id", "name": "工具名", "state": "success" | "error"}
      {"type": "done"}
      {"type": "error",  "message": "错误信息"}
    """
    sid = session_id or session_store.new_session_id()
    # 本轮开始时间：用来判断「录制会话是不是这一轮拉起的」
    turn_start = time.time()
    # 同一会话的并发请求要排队，否则后写的状态会覆盖先写的
    async with session_store.get_lock(sid):
        db = SessionLocal()
        run = None
        try:
            # 装配失败（智能体不存在 / 绑定的模型被删了 / MCP 连不上）→
            # 走 error 事件，别把流直接打断（打断的话前端只看到「连接中断」）
            try:
                run = await prepare_run(
                    db,
                    session_id=sid,
                    user_id=user_id,
                    project_id=project_id,
                    stream=True,
                    model_id=model_id,
                    agent_id=agent_id,
                    message=message,
                    prompt_ids=prompt_ids,
                    environment_key=environment_key,
                    knowledge_paths=knowledge_paths,
                )
            except BizException as e:
                yield _sse({"type": "error", "message": e.message})
                return
            except Exception as e:  # noqa: BLE001 - 装配阶段的任何异常都要兜住
                logger.exception("准备对话失败: %s", e)
                yield _sse({"type": "error", "message": f"准备对话失败：{e}"})
                return

            yield _sse({
                "type": "start",
                "model": run.model.model,
                "session_id": sid,
                "agent": run.runtime.name if run.runtime is not None else "",
                "skills": run.loaded_skills,
                "resources": run.resources,
                "workspace": run.workspace_root,
                "record_dir": run.record_dir,
            })

            # 工具名映射：ToolResultEndEvent 只带 tool_call_id，要靠这里补上名字
            tool_names: dict[str, str] = {}
            sent_text = False
            try:
                async for event in run.agent.reply_stream(UserMsg(name="user", content=run.message or message)):
                    if isinstance(event, ModelCallStartEvent):
                        sent_text = False
                    if isinstance(event, TextBlockDeltaEvent):
                        if event.delta:
                            sent_text = True
                            yield _sse({"type": "delta", "content": event.delta})
                    elif isinstance(event, ToolResultStartEvent):
                        # 部分模型一次性返回完整工具参数，直接进入工具执行阶段。
                        if event.tool_call_id not in tool_names:
                            tool_names[event.tool_call_id] = event.tool_call_name
                            yield _sse({"type": "tool", "phase": "start",
                                        "id": event.tool_call_id, "name": event.tool_call_name})
                    elif isinstance(event, (ModelCallStartEvent, ModelCallEndEvent,
                                        ToolCallStartEvent, ToolResultEndEvent)):
                        payload = _progress_event(event, tool_names)
                        if payload:
                            yield _sse(payload)
                    elif isinstance(event, RequireUserConfirmEvent):
                        # 正常情况下走不到这里 —— 权限是 DONT_ASK，AgentScope 的引擎
                        # 保证不返回 ASK（所有 ASK 都转成 DENY 并把理由回喂模型）。
                        # 万一走到了，绝不能让它把「停住」的状态存进库：
                        # session_store.save_state 会把悬空的工具调用收尾。
                        names = "、".join(tc.name for tc in event.tool_calls)
                        logger.warning(
                            "[chat] 工具调用需要人工确认，已按无人值守策略跳过: %s", names,
                        )
                    elif isinstance(event, ReplyEndEvent):
                        if event.finished_reason == ReplyFinishedReason.ERROR:
                            yield _sse({
                                "type": "error",
                                "message": _model_error_message(
                                    RuntimeError(_error_detail(event)), run.model.model,
                                ),
                            })
                            return
            except GeneratorExit:
                # 用户点了「停止」→ 断开模型流。
                # 这一轮拉起的常驻进程（录制会话）要一并收掉，
                # 否则浏览器窗口留着、下一轮还会被重新拉起。
                _stop_recording_started_after(turn_start)
                raise
            except Exception as exc:  # noqa: BLE001 - 上游任何异常都要转成业务错误
                logger.exception("AgentScope 流式调用失败: %s", exc)
                yield _sse({
                    "type": "error",
                    "message": _model_error_message(exc, run.model.model),
                })
                return

            # 一些模型仅在最后一个完整响应中给正文，不产生增量事件。
            if not sent_text and run.state.context:
                last = run.state.context[-1]
                if last.role == "assistant" and last.get_text_content():
                    yield _sse({"type": "delta", "content": last.get_text_content()})

            # 落库会话状态（下一轮就能接上上下文）
            if run.state.has_awaiting_tool_calls(settings.AI_AGENT_NAME):
                # save_state 里会把悬空的工具调用收尾，这里只是把异常显式记下来
                logger.warning("[chat] 本轮结束时仍有工具调用未收尾，已强制收尾")
            try:
                session_store.save_state(
                    db, sid, user_id, run.state, project_id, _derive_title(run.state),
                )
            except Exception:  # noqa: BLE001 - 存状态失败不影响本次回复
                logger.exception("保存会话状态失败: session=%s", sid)

            # 归档对话全文（落盘完成前端才看到 done；失败只记日志）
            _archive_run(run, sid, project_id=project_id)

            yield _sse({"type": "done"})
        except Exception as exc:  # noqa: BLE001 - 兜底：任何异常都要变成 error 事件
            # 不兜住的话，异常会让整个 SSE 生成器直接死掉：
            # 前端既收不到 error 也收不到 done → 界面永远停在「思考中」。
            logger.exception("对话流异常: %s", exc)
            yield _sse({"type": "error", "message": f"对话异常：{exc}"})
        finally:
            # 智能体带的有状态 MCP（STDIO）会起子进程，用完必须关
            if run is not None:
                await agent_runtime.close_runtime(run.runtime)
            db.close()


def _sse(payload: dict) -> str:
    """拼一帧 SSE"""
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _progress_event(event, tool_names: dict[str, str]) -> dict | None:
    """把 AgentScope 的进度事件转成 SSE payload（不是进度事件 → None）

    为什么要有这个：工具执行期间模型不再吐字，前端如果什么都不显示，
    长任务（采集几十个页面）看起来就像卡死。有了 tool / model 事件，
    前端能显示「AI 现在在跑哪个工具 / 在思考」。

    抽成纯函数是为了能直接写单测（见 tests/test_chat_progress_events.py）。
    """
    if isinstance(event, ModelCallStartEvent):
        return {"type": "model", "phase": "start"}
    if isinstance(event, ModelCallEndEvent):
        return {"type": "model", "phase": "end"}
    if isinstance(event, ToolCallStartEvent):
        tool_names[event.tool_call_id] = event.tool_call_name
        return {
            "type": "tool",
            "phase": "start",
            "id": event.tool_call_id,
            "name": event.tool_call_name,
        }
    if isinstance(event, ToolResultEndEvent):
        name = tool_names.get(event.tool_call_id, "")
        destination = event.metadata.get("aiqe") if name in project_tools.TOOL_NAMES else None
        return {
            **({"destination": destination} if destination and event.state == "success" else {}),
            "type": "tool",
            "phase": "end",
            "id": event.tool_call_id,
            "name": name,
            "state": str(event.state or ""),
        }
    return None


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
