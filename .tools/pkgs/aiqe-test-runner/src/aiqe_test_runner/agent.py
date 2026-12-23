"""智能体层（Phase 3 收口）：Agent 构造 + 兼容 chat 入口 + 事件摘要。

本文件合并了原 3 个文件的职责：
  - agent.py            兼容 chat 入口（`run_stream` / `stream`）
  - agent_builder.py    Agent 构造（`build_agent` / `load_env`）—— v3.0.2 收口
  - events.py           事件摘要（`EventSummary` / `consume_event` /
                         `summarize_stream_async`）—— v3.0 实时日志

为什么这样拆：
  - tools.py 只管「造工具」（Toolkit + 工具实例），不碰 Agent / model / state
  - agent.py 负责「拿模型 + 拿工具 + 拼 Agent + 设 state」，是 tools.py 的使用者
  - runner.py 负责「按 plan 驱动 Agent」，是 agent.py 的调用方

build_agent() 返回 (agent, tool_count)：
  - tool_count 透传自 tools.build_toolkit 的 BuiltToolkit，给 ProgressLogger
    显示用——避免再出现「硬编码 tools=6+DynamicFunctionTool」跟代码脱节的谎话

事件层（EventSummary / consume_event / summarize_stream_async）：
  - 实时消费 agentscope reply_stream 的 EventType
  - 攒出 phase_log + full_text + tool_calls
  - on_event 回调让 CLI 边收边打 stderr
"""

from __future__ import annotations

import asyncio
import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Iterable, Optional

from dotenv import dotenv_values


# ===========================================================================
# 一、Agent 构造（load_env / build_agent）
# ===========================================================================


_BASE_SYSTEM_PROMPT = "你是乐于助人的助手Friday。"


def load_env() -> dict[str, str]:
    """合并 .env + 真实环境变量。公开供 _get_model_name 等模块复用。"""
    # 显式读「当前工作目录」的 .env：dotenv 默认按调用方文件位置查找，
    # 在工具被装进独立 venv 后会找不到项目目录的 .env。
    from pathlib import Path
    env_path = Path.cwd() / ".env"
    file_env = dotenv_values(dotenv_path=env_path) if env_path.is_file() else dotenv_values()
    merged: dict[str, str] = {k: v for k, v in file_env.items() if v is not None}
    for k, v in os.environ.items():
        merged[k] = v
    return merged


def _check_required_env(env: dict[str, str]) -> None:
    from .errors import MissingConfig
    required = ["OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL_NAME"]
    missing = [n for n in required if not env.get(n) or not str(env.get(n)).strip()]
    if missing:
        raise MissingConfig(missing)


def build_agent(
    system_prompt: str,
    skills_dirs: Iterable[str] = (),
    *,
    bash_cwd: str | None = None,
) -> tuple[Any, int]:
    """构造 agentscope Agent，返回 (agent, tool_count)。

    内部步骤：
      1. 加载 + 校验 .env
      2. 构造 OpenAIChatModel（OpenAICredential）
      3. 构造 Toolkit（走 tools.build_toolkit，含 6 内置 + skill loaders）
      4. 构造 AgentState（permission BYPASS）
      5. 拼装 Agent 并返回

    Args:
        system_prompt: Agent 的系统提示
        skills_dirs: skill 加载目录列表
        bash_cwd: 6.3 起：Bash 工具的 cwd（默认 = project_dir.parent），
                   让 Write 写的相对路径文件能被 Bash 工具找到

    Raises:
        MissingConfig: .env 缺 OPENAI_API_KEY / OPENAI_BASE_URL / OPENAI_MODEL_NAME
        AgentImportError: agentscope 未安装或版本不兼容
    """
    try:
        from agentscope.agent import Agent
        from agentscope.credential import OpenAICredential
        from agentscope.model import OpenAIChatModel
        from agentscope.permission import PermissionContext, PermissionMode
        from agentscope.state import AgentState
    except Exception as e:
        from .errors import AgentImportError
        raise AgentImportError(str(e)) from e

    from .tools import build_toolkit

    env = load_env()
    _check_required_env(env)

    model = OpenAIChatModel(
        credential=OpenAICredential(
            api_key=env["OPENAI_API_KEY"],
            base_url=env["OPENAI_BASE_URL"],
        ),
        model=env["OPENAI_MODEL_NAME"],
    )

    built = build_toolkit(skills_dirs, bash_cwd=bash_cwd)

    permission_context = PermissionContext(mode=PermissionMode.BYPASS)
    state = AgentState(permission_context=permission_context)

    agent = Agent(
        name="Friday",
        system_prompt=system_prompt,
        model=model,
        toolkit=built.toolkit,
        state=state,
    )
    return agent, built.tool_count


# ===========================================================================
# 二、兼容 chat 入口（run_stream / stream）
# ===========================================================================


async def run_stream(
    prompt: str,
    *,
    system_prompt: str | None = None,
    skills_dirs: Iterable[str] = (),
    on_event: Optional[Callable[[str], None]] = None,
) -> "EventSummary":
    """直接对话入口（Phase 2 兼容）。

    跟 runner.run_plan_stream 的区别：
      - 不拼结构化 system_prompt（用最简 _BASE_SYSTEM_PROMPT）
      - 不做完整性 retry / progress logger
    """
    try:
        from agentscope.message import UserMsg
    except Exception as e:
        from .errors import AgentImportError
        raise AgentImportError(str(e)) from e

    sp = system_prompt if system_prompt else _BASE_SYSTEM_PROMPT
    agent, _tool_count = build_agent(sp, skills_dirs)
    user_msg = UserMsg(name="user", content=prompt)
    try:
        events = agent.reply_stream(user_msg)
        summary = await summarize_stream_async(events, on_event=on_event)
    except KeyboardInterrupt:
        raise
    except Exception as e:
        from .errors import AgentCallFailed
        raise AgentCallFailed(str(e)) from e

    return summary


def stream(
    prompt: str,
    *,
    system_prompt: str | None = None,
    skills_dirs: Iterable[str] = (),
    on_event: Optional[Callable[[str], None]] = None,
) -> "EventSummary":
    """同步入口。"""
    return asyncio.run(run_stream(
        prompt,
        system_prompt=system_prompt,
        skills_dirs=skills_dirs,
        on_event=on_event,
    ))


# ===========================================================================
# 三、事件摘要（EventSummary / consume_event / summarize_stream_async）
# ===========================================================================
#
# agentscope 的 reply_stream 会吐出各种 EventType：
#   TEXT_BLOCK_DELTA         —— 模型在流式生成文本（一个字一个字蹦）
#   TOOL_CALL_START          —— 模型决定要调一个工具
#   TOOL_RESULT_TEXT_DELTA   —— 工具执行的输出在流式返回
#   TOOL_RESULT_END          —— 工具执行完毕
#
# summarize_stream_async 既支持「攒完再打」（on_event=None，保留旧行为），
# 也支持「边收边打」（on_event=callback），CLI 拿 on_event 实时打 stderr。
#
# debug=True：完整参数 / result 预览加大
# use_color=True：阶段前缀灰色 / 工具名 cyan / 参数+输出黄色


@dataclass
class ToolCallRecord:
    """一次工具调用的完整记录。"""
    name: str = ""
    arguments: dict[str, Any] = field(default_factory=dict)
    result_preview: str = ""
    state: str = ""


@dataclass
class EventSummary:
    """reply_stream 收尾后的总览。"""
    phase_log: list[str] = field(default_factory=list)
    full_text: str = ""
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    # 内部 buffer（不算公开数据）
    _text_buf: list[str] = field(default_factory=list)
    _tool_result_buf: list[str] = field(default_factory=list)
    _current_tool: Optional[ToolCallRecord] = None

    def render_log(self, max_line_len: int = 120) -> str:
        if not self.phase_log:
            return ""
        return "\n".join(self._truncate(line, max_line_len) for line in self.phase_log)

    @staticmethod
    def _truncate(s: str, n: int) -> str:
        return s if len(s) <= n else s[:n] + "..."

    def finalize(self) -> None:
        """收尾：把 _text_buf 拼成 full_text。"""
        self.full_text = "".join(self._text_buf)


# 工具结果预览长度上限（按 debug 模式分档）
_TOOL_RESULT_PREVIEW_NORMAL = 200
_TOOL_RESULT_PREVIEW_DEBUG = 800
_TOOL_ARG_MAX_NORMAL = 120
_TOOL_ARG_MAX_DEBUG = 800
_TOOL_OUT_MAX_NORMAL = 80
_TOOL_OUT_MAX_DEBUG = 400

# ANSI 颜色
_C_RESET = "\033[0m"
_C_CYAN = "\033[36m"
_C_GRAY = "\033[90m"
_C_YELLOW = "\033[33m"
_C_GREEN = "\033[32m"
_C_RED = "\033[31m"


def _color(code: str, text: str, use_color: bool) -> str:
    return f"{code}{text}{_C_RESET}" if use_color else text


def _ts(use_color: bool = False) -> str:
    """当前时间戳，精度到毫秒。"""
    now = datetime.now()
    stamp = now.strftime("%H:%M:%S") + f".{now.microsecond // 1000:03d}"
    return _color(_C_GRAY, f"[{stamp}]", use_color)


def _trunc_str(s: str, n: int) -> str:
    return s if len(s) <= n else s[:n] + "..."


def consume_event(
    summary: EventSummary,
    event: Any,
    *,
    debug: bool = False,
    use_color: bool = False,
) -> list[str]:
    """处理单个事件：更新 summary + 返回本次新增的 phase_log 行。"""
    try:
        from agentscope.event import EventType
    except Exception:
        return []
    et = getattr(event, "type", None)
    if et is None:
        return []

    added: list[str] = []

    arg_max = _TOOL_ARG_MAX_DEBUG if debug else _TOOL_ARG_MAX_NORMAL
    out_max = _TOOL_OUT_MAX_DEBUG if debug else _TOOL_OUT_MAX_NORMAL
    preview_max = _TOOL_RESULT_PREVIEW_DEBUG if debug else _TOOL_RESULT_PREVIEW_NORMAL

    # 1) 模型流式生成文本
    if et == EventType.TEXT_BLOCK_DELTA:
        delta = getattr(event, "delta", "") or ""
        if delta:
            summary._text_buf.append(delta)
        if len(summary._text_buf) == 1 and not summary.tool_calls:
            tag = _color(_C_GRAY, "[aiqe-test-runner]", use_color)
            added.append(f"{tag} 思考中……（开始生成文本）")

    # 2) 模型决定调工具
    elif et == EventType.TOOL_CALL_START:
        name = getattr(event, "tool_call_name", "") or "<unknown>"
        args = getattr(event, "tool_call_arguments", None) or {}
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except Exception:
                args = {"_raw": args}
        summary._current_tool = ToolCallRecord(name=name, arguments=args)
        summary.tool_calls.append(summary._current_tool)
        tag = _color(_C_GRAY, "[aiqe-test-runner]", use_color)
        name_c = _color(_C_CYAN, name, use_color)
        added.append(f"{tag} 调用工具：{name_c}")
        args_str = _trunc_str(str(args), n=arg_max)
        args_c = _color(_C_YELLOW, args_str, use_color)
        added.append(f"        参数：{args_c}")
        if debug:
            keys = list(args.keys()) if isinstance(args, dict) else []
            extra = f"keys={keys}" if keys else "keys=<empty>"
            extra_c = _color(_C_GRAY, f"[debug] {extra}", use_color)
            added.append(f"        {extra_c}")

    # 3) 工具结果流回来（只缓冲，不打日志）
    elif et == EventType.TOOL_RESULT_TEXT_DELTA:
        delta = getattr(event, "delta", "") or ""
        if delta:
            summary._tool_result_buf.append(delta)

    # 4) 工具执行完毕
    elif et == EventType.TOOL_RESULT_END:
        state = getattr(event, "state", "") or ""
        preview = "".join(summary._tool_result_buf)
        summary._tool_result_buf.clear()
        if summary._current_tool is not None:
            summary._current_tool.result_preview = preview[:preview_max]
            summary._current_tool.state = state
        tag = _color(_C_GRAY, "[aiqe-test-runner]", use_color)
        if state.lower() in ("success", "succeeded"):
            sc = _color(_C_GREEN, f"state={state}", use_color)
        elif state.lower() in ("error", "failed", "failure"):
            sc = _color(_C_RED, f"state={state}", use_color)
        else:
            sc = _color(_C_GRAY, f"state={state or '?'}", use_color)
        added.append(f"{tag} 工具执行完毕（{sc}）")
        if preview:
            snippet = _trunc_str(preview[:out_max].replace("\n", " "), n=out_max)
            snippet_c = _color(_C_YELLOW, snippet, use_color)
            added.append(f"        输出前 {out_max} 字：{snippet_c}")
            if debug:
                total_len = len(preview)
                truncated = "已截断" if total_len > out_max else "完整"
                meta_c = _color(_C_GRAY, f"[debug] total_len={total_len}, {truncated}", use_color)
                added.append(f"        {meta_c}")

    return added


def format_event_line(line: str, *, use_color: bool = False) -> str:
    """给一条 phase_log 行加时间戳前缀。"""
    return f"{_ts(use_color)} {line}"


async def summarize_stream_async(
    events: Any,
    on_event: Optional[Callable[[str], None]] = None,
    *,
    debug: bool = False,
    use_color: bool = False,
) -> EventSummary:
    """消费事件流 + 产出 EventSummary。

    on_event：可选回调，每收到一个 phase_log 新行就调一次（用于实时打 stderr）。
    传 None 表示攒完再打（保留旧行为）。

    debug=True：consume_event 打更多内容（完整参数 / preview 加大）
    use_color=True：consume_event 打的内容带 ANSI 颜色
    """
    summary = EventSummary()
    async for event in events:
        for line in consume_event(summary, event, debug=debug, use_color=use_color):
            stamped = format_event_line(line, use_color=use_color)
            summary.phase_log.append(stamped)
            if on_event is not None:
                try:
                    on_event(stamped)
                except Exception:
                    pass
    summary.finalize()
    return summary