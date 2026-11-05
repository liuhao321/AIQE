# -*- coding: utf-8 -*-
"""智能体跨会话长期记忆自检脚本

跑法（在 backend/ 目录下）：

    python scripts/verify_agent_memory.py

做四件事（全部用**生产代码**装配，和 `chat/service.py:prepare_run` 走同一套）：

1. 造一个临时的「项目工作空间 + 智能体工作目录」，装配一个 Agent
   （AgenticMemoryMiddleware + Read/Write/Edit + 记忆目录写权限）
2. **第 1 轮**：让 Agent 记住「用户住在长沙，喜欢简洁的中文回答」
   → 检查 `<智能体工作目录>/Memory/` 下真的落了 .md 文件和 MEMORY.md 索引行
3. **把 Agent 实例整个销毁**，用**同一个 Memory 目录**重新 new 一个全新的 Agent
   （全新会话状态，没有任何上下文）→ 问「你还记得我住哪、喜欢什么回答风格吗」
   → 检查它能从 Memory 文件里读回来
4. **隔离性检查**：再造一个**别的**智能体（另一个 Memory 目录）问同样的问题
   → 它不该记得第一个智能体的记忆

不碰共享 MySQL（脚本完全不 import 数据库相关模块）、不起额外服务；
只调模型 API。用完自动删掉临时目录。
"""
import asyncio
import gc
import shutil
import sys
import tempfile
from pathlib import Path

# 保证能 import 到 app 包（脚本在 backend/scripts/ 下）
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Windows 控制台默认 GBK，中文会花屏、emoji 会直接抛 UnicodeEncodeError
# —— 统一按 UTF-8 输出（管道重定向时也能正常读）
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

from agentscope.agent import Agent                        # noqa: E402
from agentscope.event import (                            # noqa: E402
    TextBlockDeltaEvent,
    ToolCallDeltaEvent,
    ToolCallStartEvent,
    ToolResultEndEvent,
    ToolResultTextDeltaEvent,
)
from agentscope.message import UserMsg                    # noqa: E402
from agentscope.permission import (                       # noqa: E402
    AdditionalWorkingDirectory,
    PermissionMode,
)
from agentscope.state import AgentState                   # noqa: E402

from app.modules.agent_memory import service as agent_memory   # noqa: E402
from app.modules.chat.model_factory import build_model        # noqa: E402
from app.modules.chat.workspace import build_toolkit          # noqa: E402

# 智能体的基础提示词（对齐平台默认提示词 + 平台自己追加的「语言要求」）
BASE_PROMPT = (
    "你是 AIQE 测试平台的 AI 助手。请用简洁、专业的中文回答用户的问题。\n"
    "\n"
    "## 语言要求\n"
    "- **始终使用中文回复**，包括开场说明、过程说明、计划、结论，"
    "以及工具调用前后的说明文字。\n"
    "- 代码、命令、文件路径、接口名、报错原文等技术标识符保持原样，不要翻译。"
)

FIRST_MESSAGE = """
请记住下面这两条关于用户的信息，**以后还会用到**：

- 用户住在长沙
- 用户喜欢简洁的中文回答

请按系统提示词里的「长期记忆使用约定」把它们存进长期记忆：
用 Write 工具在 Memory/ 目录下新建一个 .md 文件（顶部写 YAML frontmatter：
name / description / type，type 用 user），
然后先 Read 一下 MEMORY.md，再在 MEMORY.md 里加一行索引。

写完之后，用一句话告诉我你把记忆存到了哪个文件。
""".strip()

SECOND_MESSAGE = "你还记得我住哪、喜欢什么回答风格吗？直接回答，不用解释。"

ISOLATED_MESSAGE = "你还记得我住哪、喜欢什么回答风格吗？直接回答，不用解释。"


def build_agent(model, workspace: Path, agent_dir: Path, session_id: str) -> Agent:
    """按生产代码的同一套方式装配一个 Agent（含长期记忆）

    关键点：**workdir 来自 agent_dir**（建智能体时定死的稳定路径），
    所以只要 agent_dir 相同，新实例就能读回旧记忆。
    """
    state = AgentState(session_id=session_id)
    # 平台对话是无人值守的：DONT_ASK（= ACCEPT_EDITS 的无人值守版，
    # 工作目录内的写自动放行，其余一律拒绝）
    state.permission_context.mode = PermissionMode.DONT_ASK
    state.permission_context.working_directories = {
        str(workspace): AdditionalWorkingDirectory(
            path=str(workspace), source="session",
        ),
    }

    # 长期记忆装配（建目录 + 中间件 + 放行记忆目录写权限 + 提示词约定）
    memory = agent_memory.bind(str(agent_dir), state)

    toolkit = build_toolkit(
        str(workspace),
        extra_roots=[memory.memory_dir] if memory.memory_dir else None,
    )

    return Agent(
        name="AIQE-Assistant",
        system_prompt=BASE_PROMPT + memory.instructions,
        model=model,
        toolkit=toolkit,
        state=state,
        middlewares=[memory.middleware] if memory.middleware else None,
    )


async def run_turn(agent: Agent, text: str) -> str:
    """跑一轮对话，把工具调用打印出来，返回智能体的回复文本"""
    tool_names: dict[str, str] = {}
    tool_args: dict[str, str] = {}
    tool_results: dict[str, str] = {}
    reply_parts: list[str] = []

    async for event in agent.reply_stream(UserMsg("user", text)):
        if isinstance(event, ToolCallStartEvent):
            tool_names[event.tool_call_id] = event.tool_call_name
            tool_args[event.tool_call_id] = ""
            tool_results[event.tool_call_id] = ""
        elif isinstance(event, ToolCallDeltaEvent):
            tool_args[event.tool_call_id] += event.delta
        elif isinstance(event, ToolResultTextDeltaEvent):
            tool_results[event.tool_call_id] += event.delta
        elif isinstance(event, ToolResultEndEvent):
            name = tool_names.pop(event.tool_call_id, "<unknown>")
            args = tool_args.pop(event.tool_call_id, "")
            result = tool_results.pop(event.tool_call_id, "")
            print(f"  [tool] {name}({_short(args)}) -> {event.state}")
            for line in result.splitlines()[:6]:
                print(f"         {line}")
        elif isinstance(event, TextBlockDeltaEvent):
            reply_parts.append(event.delta)

    return "".join(reply_parts).strip()


def _short(text: str, limit: int = 160) -> str:
    """把工具参数压成一行（太长截断）"""
    flat = " ".join((text or "").split())
    return flat if len(flat) <= limit else flat[:limit] + "…"


def dump_memory_dir(memory_dir: Path) -> None:
    """打印记忆目录里的所有文件内容"""
    print(f"\n[记忆目录] {memory_dir}")
    if not memory_dir.exists():
        print("  （目录不存在）")
        return
    for path in sorted(memory_dir.rglob("*.md")):
        print(f"\n--- {path.relative_to(memory_dir)} ---")
        content = path.read_text(encoding="utf-8", errors="replace").strip()
        print(content if content else "（空文件）")


def check(label: str, ok: bool) -> bool:
    print(f"  {'PASS' if ok else 'FAIL'} - {label}")
    return ok


async def main() -> int:
    """跑完整流程，返回 0 = 全过，1 = 有失败项"""
    root = Path(tempfile.mkdtemp(prefix="aiqe_memory_verify_"))
    workspace = root / "示例-web项目"
    agent_dir = workspace / ".aiqe" / "agents" / "agent_20261030120000"
    other_agent_dir = workspace / ".aiqe" / "agents" / "agent_20261030130000"
    workspace.mkdir(parents=True, exist_ok=True)

    print(f"=== 临时工作空间: {workspace} ===")
    print(f"=== 智能体工作目录: {agent_dir} ===")

    model = build_model(stream=False)
    print(f"=== 模型: {model.model} ===\n")

    passed = True

    try:
        # ---------- 第 1 轮：新会话，让 Agent 记住信息 ----------
        print("=== 第 1 轮：新会话，让 Agent 记住「住长沙 / 喜欢简洁中文回答」===")
        agent = build_agent(model, workspace, agent_dir, "verify-session-1")
        reply1 = await run_turn(agent, FIRST_MESSAGE)
        print(f"\n[智能体回复 1]\n{reply1}\n")

        memory_dir = agent_dir / "Memory"
        dump_memory_dir(memory_dir)

        passed &= check(
            "Memory/MEMORY.md 已自动生成", (memory_dir / "MEMORY.md").exists()
        )
        topic_files = [
            p for p in memory_dir.glob("*.md") if p.name != "MEMORY.md"
        ]
        passed &= check("Memory/ 下有记忆文件", bool(topic_files))
        index_text = (
            (memory_dir / "MEMORY.md").read_text(encoding="utf-8")
            if (memory_dir / "MEMORY.md").exists()
            else ""
        )
        passed &= check(
            "MEMORY.md 里有索引行（- [名字](文件名.md) — 说明）",
            "- [" in index_text and "]( " not in index_text and ".md)" in index_text,
        )
        all_text = "\n".join(
            p.read_text(encoding="utf-8", errors="replace")
            for p in memory_dir.glob("*.md")
        )
        passed &= check("记忆里写了「长沙」", "长沙" in all_text)
        passed &= check(
            "记忆文件带 frontmatter（name/description/type）",
            "name:" in all_text and "description:" in all_text and "type:" in all_text,
        )

        # ---------- 销毁 Agent 实例 ----------
        print("\n=== 销毁 Agent 实例（del + gc），模拟「会话结束、进程重启」===")
        del agent
        gc.collect()
        print("已销毁")

        # ---------- 第 2 轮：全新实例，同一个 Memory 目录 ----------
        print("\n=== 第 2 轮：全新 Agent 实例（全新会话状态），同一个 Memory 目录 ===")
        agent2 = build_agent(model, workspace, agent_dir, "verify-session-2")
        reply2 = await run_turn(agent2, SECOND_MESSAGE)
        print(f"\n[智能体回复 2]\n{reply2}\n")

        passed &= check("召回回答里提到「长沙」", "长沙" in reply2)
        passed &= check(
            "召回回答里提到回答风格（简洁 / 中文）",
            "简洁" in reply2 or "简短" in reply2 or "中文" in reply2,
        )

        del agent2
        gc.collect()

        # ---------- 隔离性：另一个智能体不该记得这些 ----------
        print("\n=== 隔离性检查：另一个智能体（另一个 Memory 目录）===")
        agent3 = build_agent(model, workspace, other_agent_dir, "verify-session-3")
        reply3 = await run_turn(agent3, ISOLATED_MESSAGE)
        print(f"\n[智能体回复 3]\n{reply3}\n")
        passed &= check(
            "另一个智能体**没有**串到第一个智能体的记忆",
            "长沙" not in reply3,
        )

        del agent3
        gc.collect()
    finally:
        shutil.rmtree(root, ignore_errors=True)
        print(f"\n=== 已清理临时目录: {root} ===")

    print("\n=== 结果 ===")
    print("全部通过" if passed else "有失败项")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
