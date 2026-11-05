"""智能体的跨会话长期记忆（AgentScope AgenticMemoryMiddleware 方案）

记忆是**本地 Markdown 文件**，放在智能体自己的工作空间里：

    <项目工作空间>/.aiqe/agents/agent_<时间戳>/Memory/
    ├── MEMORY.md    # 索引（每次对话都进系统提示词）
    └── user_x.md    # 一条记忆一个文件（YAML frontmatter + 正文）

`agent_<时间戳>` 这一层在建智能体时就定死了（写进 `agent_configs.workspace_path`），
所以同一个智能体不管换多少个会话、进程重启几次，都指向**同一个** Memory 目录 ——
这就是「跨会话长期记忆」的全部机制：**没有向量库、没有额外服务，只有本地文件**。

三个角色分工（照搬 AgentScope 官方方案）：

| 角色 | 干什么 | 代码 |
|------|--------|------|
| `AgenticMemoryMiddleware` | 往系统提示词注入 MEMORY.md 索引；每轮对话异步挑出相关记忆文件 | 本模块 `build_middleware` |
| Read / Write / Edit 工具 | **由智能体自己**写记忆文件、写索引 | `chat` 模块的 toolkit（本模块只放行目录） |
| 本模块 | 把上面这些接到 Agent 上（目录 / 工具白名单 / 提示词约定） | `bind` |

依赖方向：本模块**不依赖** chat / agent_runtime，只被它们调用（单向、无环）。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from agentscope.middleware import AgenticMemoryMiddleware
from agentscope.permission import AdditionalWorkingDirectory
from agentscope.state import AgentState
from agentscope.tool import LocalBackend

logger = logging.getLogger("app.agent_memory")

# 记忆目录名（相对智能体工作目录）
MEMORY_DIR_NAME = "Memory"
# 索引文件名（记忆目录里唯一固定存在的文件）
MEMORY_INDEX_NAME = "MEMORY.md"

# 「长期记忆使用约定」——追加到系统提示词末尾。
# 中间件的默认说明（AgentScope 的 Auto Memory 章节）也会进系统提示词，
# 这里是 AIQE 自己的**补充约定**：字段、正文结构、索引行格式都写死，
# 免得同一个智能体每次写出来的记忆长得都不一样。
_MEMORY_INSTRUCTIONS = """
## 长期记忆使用约定
- 你的工作目录下有一个 Memory 文件夹（`{memory_dir}`），里面有一个 MEMORY.md 索引文件。
- 遇到值得长期保留的信息（用户偏好、项目决策、踩坑反馈、重要参考资料），
  就用 Write 工具在 Memory/ 下新建一个 .md 文件。
- 每个 .md 文件顶部必须写 YAML frontmatter，包含三个字段：
  - name（简短名字）
  - description（一句话描述，要写具体，未来靠它判断要不要召回）
  - type（只能是 user / feedback / project / reference 四种之一）
- 对于 feedback 和 project 类型的记忆，正文固定三段式：
  先写规则或事实，然后另起一行写 "Why:" 解释原因，
  再另起一行写 "How to apply:" 说明下次怎么用。
- 每新建一个记忆文件，必须同步在 MEMORY.md 里加一行索引，
  格式是 "- [名字](文件名.md) — 一句话说明"。
- 只有"以后真的还会用到"的信息才写，临时话题、一次性指令别写进去，
  避免记忆目录膨胀。
"""


@dataclass
class MemoryBinding:
    """记忆装配结果（`bind` 的返回值）"""

    memory_dir: str = ""
    """记忆目录的绝对路径（`<智能体工作目录>/Memory`）；没装配 = 空串"""

    middleware: AgenticMemoryMiddleware | None = None
    """要挂到 Agent 的 `middlewares` 上的中间件；没装配 = None"""

    instructions: str = ""
    """要追加到系统提示词末尾的「长期记忆使用约定」；没装配 = 空串"""


def memory_dir_of(agent_dir: str) -> str:
    """智能体的记忆目录（绝对路径）：`<智能体工作目录>/Memory`

    `agent_dir` 取不到（智能体没配工作空间）→ 空串。
    """
    if not agent_dir:
        return ""
    return str(Path(agent_dir) / MEMORY_DIR_NAME)


def ensure_layout(agent_dir: str) -> str:
    """建好记忆目录 + 空的 MEMORY.md 索引（幂等），返回记忆目录绝对路径

    **为什么要自己建**：中间件的 `_ensure_layout` 只在第一次对话、
    拼系统提示词的时候才建 MEMORY.md —— 也就是说「智能体跑起来」这件事本身
    不会留下任何痕迹。这里提前建好，验收标准里的
    「每个 Agent 跑起来后，它工作空间下能自动生成 Memory/MEMORY.md」才成立。

    MEMORY.md 建出来是**空的**：它是索引，内容由智能体自己一行行追加；
    官方中间件也是这么做的（存在就不覆盖，避免手工编辑被冲掉）。
    """
    mem_dir = memory_dir_of(agent_dir)
    if not mem_dir:
        return ""
    try:
        Path(mem_dir).mkdir(parents=True, exist_ok=True)
        index = Path(mem_dir) / MEMORY_INDEX_NAME
        if not index.exists():
            index.write_text("", encoding="utf-8")
    except OSError as exc:
        # 建不出来也不能影响对话（智能体照样能聊天，只是没有长期记忆）
        logger.warning("[agent_memory] 建记忆目录失败: dir=%s err=%s", mem_dir, exc)
        return ""
    return mem_dir


def build_middleware(agent_dir: str) -> AgenticMemoryMiddleware | None:
    """装配 AgentScope 的 `AgenticMemoryMiddleware`

    - `workdir` = 智能体自己的工作目录（中间件在它下面建 `Memory/`）
    - `memory_dir` = `"Memory"`（固定目录名）
    - `backend` = 默认的 `LocalBackend`（本地文件，不引向量库、不起服务）

    注意 `workdir` 必须是**稳定**的目录 —— 它来自 `agent_configs.workspace_path`，
    建智能体时写死的，不会每次会话重新生成，所以新会话能读回旧记忆。
    """
    if not agent_dir:
        return None
    return AgenticMemoryMiddleware(
        workdir=str(agent_dir),
        memory_dir=MEMORY_DIR_NAME,
        backend=LocalBackend(),
    )


def grant_write_permission(state: AgentState, mem_dir: str) -> None:
    """把记忆目录加进「可写工作目录白名单」

    白名单里的目录，Write / Edit 在 `ACCEPT_EDITS`（及其无人值守版 `DONT_ASK`）
    模式下会被**自动放行**；不在白名单里的写操作会被拒（`DENY`），
    智能体只会看到一句「权限被拒绝」，改不了道。

    所以这一行是「智能体能自己写记忆文件」的前提。
    """
    if not mem_dir:
        return
    state.permission_context.working_directories[mem_dir] = (
        AdditionalWorkingDirectory(
            path=mem_dir,
            source="agent-memory",
        )
    )


def instructions(mem_dir: str) -> str:
    """「长期记忆使用约定」提示词段（追加到系统提示词末尾）"""
    if not mem_dir:
        return ""
    return _MEMORY_INSTRUCTIONS.format(memory_dir=mem_dir)


def bind(agent_dir: str, state: AgentState) -> MemoryBinding:
    """一站式装配记忆：建目录 + 造中间件 + 放行写权限 + 生成提示词约定

    Args:
        agent_dir: 智能体自己的工作目录（稳定路径）；空串 = 不装配记忆
        state: 本次对话的会话状态（用来放行记忆目录的写权限）

    Returns:
        MemoryBinding（`memory_dir` 为空 = 没装配）
    """
    if not agent_dir:
        return MemoryBinding()

    mem_dir = ensure_layout(agent_dir)
    if not mem_dir:
        return MemoryBinding()

    middleware = build_middleware(agent_dir)
    grant_write_permission(state, mem_dir)
    return MemoryBinding(
        memory_dir=mem_dir,
        middleware=middleware,
        instructions=instructions(mem_dir),
    )
