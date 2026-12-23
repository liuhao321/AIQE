"""主调度器（Phase 6 loop 模式 + flow 强约束）。

4.0 起改用「按 flow 循环执行」架构（loop 模式）。

6.0 进一步细化：每个 task 拆成 input/detail/output 三段式，代码侧强约束：

  - task.input：dict[str, str]，jinja2 模板（用 flow.context 渲染）
  - task.detail：str，jinja2 模板（用 rendered_input + flow.context 渲染）
  - task.output：list[TaskOutputSpec]，regex 规则（从 agent stdout 抽取）
  - flow.context：dict，初始 = env vars + dynamic-function 输出，
                  每个 task 执行完后用 output 抽取结果更新

执行流程：
  1. 加载 plan + flow + env vars + 解析所有 task spec
     （dynamic-function 类型的 task 在这一步就被子进程执行，结果预填到 context）
  2. 构造短 system_prompt（loop 规则 + plan 元信息）
  3. 构造 Agent（一次）
  4. for task in case_flow.tasks：
       - dynamic-function: 已在 build 阶段执行，记录 [OK]，跳过 Agent
       - 其他：flow_executor 渲染 input + detail → UserMsg → Agent
              flow_executor 用 output regex 抽取变量 → context.update
              解析 [OK]/[FAIL]；不完整则 retry 一次
              失败立即返回（fail-fast）
  5. 汇总输出

为什么 v6.0 比 5.0 更可控：
  - Agent 不再负责变量抽取（regex 由代码执行）
  - Agent 不再负责变量替换（jinja2 由代码渲染）
  - Agent 看到的是「渲染后的 detail」，不再有 {{xxx}} 占位符
  - 失败/成功判定可以审计（runner 用 task.output 实际匹配数量评估）
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional, Iterable

from jinja2 import TemplateError

from .agent import build_agent, load_env
from .agent import EventSummary, summarize_stream_async
from .errors import (
    AgentCallFailed,
    AgentImportError,
    PlanParseError,
)
from .dynamic_function import call_dynamic_func_subprocess, set_dynamic_debug
from .flow_executor import (
    extract_outputs_unified,
    render_task_detail,
    render_task_input,
)
from .plan_loader import (
    load_case,
    load_env_vars,
    load_flow,
    load_plan,
    render_template,
    resolve_inputs,
)
from .schema import Case, CaseFlow, Flow, Plan, PlanFlowRef, Task


# Loop 模式的基础 system_prompt（短，只描述「每次跑一个 task」的规则）。
# 6.0 强调：Agent 不需要做变量替换/抽取，detail 已经是渲染好的文本。
_BASE_SYSTEM_PROMPT = """\
你是乐于助人的 AI 测试执行助手。
你会被**逐个**收到 task——每次 user 消息只包含**一个** task，且 detail 已经被代码渲染好（**没有任何 {{变量}} 占位符**）。请专心执行当前 task，不要预想后面还有哪些 task。

【输出格式】每个 task 都必须输出以下行（runner 按这些行解析成败）：
- 成功：`[OK] task=<任务标题>`
- 失败：`[FAIL] task=<任务标题> reason=<一句话原因>`

【强制规则 —— 违反任一条都会被 runner 判为不完整】
1. **每个 task 都必须打一行** `[OK] task=<标题>` 或 `[FAIL] task=<标题> reason=...`。
2. **不许写过渡语**：不要写"我将..."/"让我..."/"接下来..."/"现在..."/"看起来..."。
3. **变量由 runner 抽取**：你**不需要**自己管理 `{{登录Token}}` 之类的占位符。
   runner 会用 task.output 定义的 regex 从你的输出里自动抽取，写到 flow.context。
   你只需要在工具输出里包含那些变量（如「Token: eyJxxx」），runner 会自己抓。
4. **失败也要打 `[FAIL]` 一行**（带 reason），不要静默放弃。
5. **严格按 detail 描述执行**：detail 是代码渲染后的精确指令，不要自己改步骤、不要跳过步骤。

【工具调用约定】
- 执行 api 任务：用 `curl`（中文路径 / 引号转义没问题，curl 自己处理）
- 执行 web 任务：用 `aiqe-web-cli`（AI 视觉定位）
- 执行 app 任务：用 `aiqe-android-cli`（AI 视觉定位）
"""


# ---------------------------------------------------------------------------
# 进度日志
# ---------------------------------------------------------------------------


class ProgressLogger:
    """进度日志：打 stderr，flush=True，每条带时间戳。

    设计目标：用户敲完命令立刻能看到「在干啥」，而不是盯空白屏幕。
    所有 print 走 stderr（和 [OK]/[FAIL] 主输出分流，方便脚本 capture stdout）。

    颜色规则：
      - 时间戳统一灰色（90）
      - banner cyan 加粗（36 + 1）
      - step_start 黄色（33）/ step_done 绿色（32）/ step_fail 红色（31）
      - debug 紫色（35）/ warn 黄色（33）
    """

    # ANSI 颜色码（不用 dataclass 直接常量，省 import）
    _C_RESET = "\033[0m"
    _C_BOLD = "\033[1m"
    _C_GRAY = "\033[90m"
    _C_CYAN = "\033[36m"
    _C_YELLOW = "\033[33m"
    _C_GREEN = "\033[32m"
    _C_RED = "\033[31m"
    _C_MAGENTA = "\033[35m"

    def __init__(
        self,
        enabled: bool = True,
        debug: bool = False,
        *,
        stream=None,  # 默认 sys.stderr
    ) -> None:
        # 注意：实例属性叫 debug_enabled（不是 debug），避免覆盖同名方法
        self.enabled = enabled
        self.debug_enabled = debug
        self.stream = stream if stream is not None else sys.stderr
        self._use_color = self._detect_color()

    def _detect_color(self) -> bool:
        """判断是否启用颜色：
          - NO_COLOR 环境变量（任意非空）→ 禁用
          - 输出不是 TTY（被重定向到文件 / pipe）→ 禁用
          - Windows 下试图 enable VT（让旧 cmd.exe 也支持 ANSI）→ 失败就放弃
        """
        try:
            import os
            if os.environ.get("NO_COLOR"):
                return False
            # Windows 10 1607+ 的 cmd.exe 默认支持 VT，但需要 enable
            if sys.platform == "win32":
                try:
                    import ctypes
                    kernel32 = ctypes.windll.kernel32
                    # ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x4
                    kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 0x4 | 0x7)
                except Exception:
                    pass  # 静默放弃，fallback 到无颜色
            return hasattr(self.stream, "isatty") and self.stream.isatty()
        except Exception:
            return False

    def _c(self, color: str, text: str) -> str:
        """给 text 上色（_use_color=False 时返回原样）。"""
        if not self._use_color:
            return text
        return f"{color}{text}{self._C_RESET}"

    def _ts(self) -> str:
        """毫秒级时间戳（debug 模式更精细）。"""
        now = datetime.now()
        return now.strftime("%H:%M:%S") + f".{now.microsecond // 1000:03d}"

    def _emit(self, prefix_colored: str, body: str, *, indent: int = 0) -> None:
        """统一出口：时间戳 + 缩进 + 彩色前缀 + 正文，全部走 stderr + flush。"""
        if not self.enabled:
            return
        ts = self._c(self._C_GRAY, f"[{self._ts()}]")
        pad = "  " * indent
        print(f"{ts} {pad}{prefix_colored} {body}", file=self.stream, flush=True)

    # 公开 API --------------------------------------------------------------

    def log(self, msg: str, *, indent: int = 0) -> None:
        """普通信息（无彩色前缀）。"""
        self._emit("", msg, indent=indent)

    def debug(self, msg: str, *, indent: int = 0) -> None:
        """debug-only 信息：debug_enabled=False 时静默丢弃。

        debug 模式下打紫色 🔍 前缀，方便和普通日志区分。
        """
        if not self.debug_enabled:
            return
        prefix = self._c(self._C_MAGENTA, "🔍")
        self._emit(prefix, msg, indent=indent)

    def warn(self, msg: str, *, indent: int = 0) -> None:
        """警告（始终打；黄色 ⚠ 前缀）。"""
        prefix = self._c(self._C_YELLOW, "⚠")
        self._emit(prefix, msg, indent=indent)

    def banner(self, title: str, *, subtitle: str = "") -> None:
        """启动 banner：═══ 上下框线 + emoji + 彩色标题。"""
        if not self.enabled:
            return
        ts = self._c(self._C_GRAY, f"[{self._ts()}]")
        line = "═" * 64
        bar = self._c(self._C_CYAN, line)
        rocket = self._c(self._C_CYAN, "🚀")
        title_colored = self._c(self._C_BOLD + self._C_CYAN, title)
        print(f"{ts} {bar}", file=self.stream, flush=True)
        print(f"{ts} {rocket} {title_colored}", file=self.stream, flush=True)
        if subtitle:
            sub_colored = self._c(self._C_GRAY, subtitle)
            print(f"{ts}    {sub_colored}", file=self.stream, flush=True)
        print(f"{ts} {bar}", file=self.stream, flush=True)

    def step_start(self, label: str) -> None:
        prefix = self._c(self._C_YELLOW, "→")
        self._emit(prefix, label)

    def step_done(self, label: str, detail: str = "") -> None:
        suffix = f"  ({self._c(self._C_GRAY, detail)})" if detail else ""
        prefix = self._c(self._C_GREEN, "✓")
        # detail 走灰色避免抢色
        self._emit(prefix, f"{label}{suffix}")

    def step_fail(self, label: str, err: str) -> None:
        prefix = self._c(self._C_RED, "✗")
        err_colored = self._c(self._C_RED, err)
        self._emit(prefix, f"{label}  — {err_colored}")

    def exception(self, label: str, exc: BaseException) -> None:
        """打一个异常：debug 模式打完整 traceback，否则只打 type + message。

        用法：progress.exception("构造 Agent 失败", e)
        """
        if self.debug_enabled:
            import traceback
            tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
            for line in tb.rstrip("\n").split("\n"):
                prefix = self._c(self._C_RED, "✗")
                tb_colored = self._c(self._C_RED, line)
                self._emit(prefix, tb_colored)
        else:
            self.step_fail(label, f"{type(exc).__name__}: {exc}")


# ---------------------------------------------------------------------------
# Plan → 可执行上下文
# ---------------------------------------------------------------------------


def _build_flow_context(
    plan: Plan,
    flow_ref: "PlanFlowRef",
    env_vars: dict[str, Any],
    project_dir: Path,
    progress: Optional[ProgressLogger] = None,
    *,
    flow_idx: int = 0,
    flow_total: int = 0,
) -> tuple["Flow", "CaseFlow", dict[str, Any], list[dict[str, Any]]]:
    """加载并解析**单个 flow**，返回 (flow, case_flow, variables, task_specs)。

    6.2 行为：
      - variables = env_vars 副本（**隔离**：不继承其他 flow 的 dynamic-function 输出）
      - dynamic-function task 在此阶段子进程执行 → 结果预填到 variables
      - task_specs 是给 Agent 看的 dict 列表（web/app 塞 _case_obj 给 flow_executor）

    参数：
      - flow_idx / flow_total 仅用于日志前缀（让用户看到「正在处理第几个 flow」）
    """
    if progress:
        prefix = f"Flow {flow_idx}/{flow_total} · " if flow_total > 1 else ""
        progress.step_start(f"{prefix}加载 flow: {flow_ref.name or flow_ref.source_flow_file}")
    flow = load_flow(flow_ref, project_dir)

    if not flow.case_flows:
        raise PlanParseError(flow.source_path, "flow.case_flows 为空")
    case_flow = flow.case_flows[0]

    if progress:
        progress.step_done(
            f"flow 解析",
            f"{len(case_flow.tasks)} tasks (case_flow={case_flow.flow_id or '?'})",
        )

    # 隔离的 context 起点：只继承 plan 级 env_vars（其他 flow 的产物不进来）
    variables: dict[str, Any] = dict(env_vars)
    if progress:
        progress.log(
            f"context 起始：{len(variables)} 个 env vars（隔离模式：不继承其他 flow 的动态输出）",
            indent=1,
        )

    task_specs: list[dict[str, Any]] = []
    for idx, task in enumerate(case_flow.tasks, 1):
        if progress:
            progress.step_start(f"Task {idx}/{len(case_flow.tasks)}: {task.title} ({task.kind})")
        spec = _build_task_spec(task, variables, project_dir, progress=progress)
        task_specs.append(spec)
        if "error" in spec:
            if progress:
                progress.step_fail(f"Task {idx}", spec["error"])
            continue
        if progress:
            detail = ""
            if task.kind == "dynamic-function":
                outputs = spec.get("outputs", {}) or {}
                detail = f"outputs={list(outputs.values())}"
            elif task.kind == "api" and "case" in spec:
                detail = f"case={spec['case']['case_id'][:16]}..."
            elif task.kind in ("web", "app") and "case_relative_path" in spec:
                detail = f"case={spec.get('case_id', '?')[:16]}... ({spec['case_relative_path']})"
            progress.step_done(f"Task {idx} 解析", detail)
        # dynamic-function 的输出填到本 flow 的 variables（隔离）
        if task.kind == "dynamic-function" and task.dynamic_func:
            injected = []
            for cn, en in task.dynamic_func.output_keys.items():
                if en in spec.get("_resolved_outputs", {}):
                    variables[cn] = spec["_resolved_outputs"][en]
                    injected.append(f"{cn}={variables[cn]!r}")
            if injected and progress:
                progress.log(f"动态函数输出已注入 context：{', '.join(injected)}", indent=1)

    return flow, case_flow, variables, task_specs


def build_execution_context(
    plan_id: str,
    project_dir: Path,
    extra_system_prompt: str = "",
    progress: Optional[ProgressLogger] = None,
    flow_ref: Optional["PlanFlowRef"] = None,
) -> tuple[Plan, dict[str, Any], list[dict[str, Any]], str, "Flow"]:
    """加载 + 解析 + 拼装，返回：
      (plan, variables, task_specs, system_prompt, flow)

    6.2 行为：
      - 若指定 flow_ref → 只解析该 flow（pytest 模式：每个 pytest case 单独调）
      - 若未指定 → 取 plan.flows[0]（保留 6.0/6.1 的旧行为，避免破坏下游调用方）
      - 新代码请直接用 _build_flow_context
    """
    plan = load_plan(plan_id, project_dir)
    if progress:
        progress.step_done(f"加载 plan: {plan.name}", f"id={plan.plan_id}, {len(plan.flows)} flows")

    env_vars = load_env_vars(plan.environment_key, project_dir)
    if progress:
        progress.step_done(f"加载环境变量 ({plan.environment_key or '<无>'})", f"{len(env_vars)} vars")

    if not plan.flows:
        raise PlanParseError(plan.source_path, "plan.flows 为空")
    chosen = flow_ref or plan.flows[0]

    flow, case_flow, variables, task_specs = _build_flow_context(
        plan, chosen, env_vars, project_dir, progress=progress,
    )

    if progress:
        progress.step_start("拼装 system_prompt（loop 模式）")
    system_prompt = _assemble_loop_system_prompt(plan, extra_system_prompt)
    if progress:
        progress.step_done("system_prompt 拼装完成", f"{len(system_prompt)} chars")
    return plan, variables, task_specs, system_prompt, flow


def _build_task_spec(
    task: Task,
    variables: dict[str, Any],
    project_dir: Path,
    progress: Optional[ProgressLogger] = None,
) -> dict[str, Any]:
    """把单个 task 解析成给 Agent 看的 dict。

    6.0：web/app 也把完整 case dataclass 塞 spec（给 flow_executor 用）。
    """
    spec: dict[str, Any] = {
        "title": task.title,
        "kind": task.kind,
    }

    if task.kind == "dynamic-function" and task.dynamic_func:
        df = task.dynamic_func
        if progress:
            progress.log(f"调用动态函数: {df.func_code}（独立 Python 子进程）", indent=1)
        try:
            raw_result = call_dynamic_func_subprocess(
                df.func_code,
                str(project_dir),
                env_vars=dict(variables),
            )
        except Exception as e:
            spec["dynamic_func_code"] = df.func_code
            spec["error"] = str(e)
            return spec

        resolved_outputs: dict[str, Any] = {}
        for cn, en in df.output_keys.items():
            if en in raw_result:
                resolved_outputs[cn] = raw_result[en]
        spec["dynamic_func_code"] = df.func_code
        spec["outputs"] = resolved_outputs
        spec["_resolved_outputs"] = raw_result
        return spec

    if task.kind in ("api", "web", "app"):
        source_id = task.source_id
        if not source_id:
            spec["error"] = f"task '{task.title}' 缺 source_id"
            return spec
        try:
            case = load_case(source_id, project_dir)
        except Exception as e:
            spec["error"] = f"加载 case (source_id={source_id}) 失败：{e}"
            return spec

        if task.kind == "api":
            api = task.api or None
            api_inputs = api.input_datas if api else task.input_datas
            resolved_inputs = resolve_inputs(api_inputs, variables, task.title)

            all_inputs = {str(i.get("name")): str(i.get("value")) for i in case.input_datas}
            all_inputs.update(resolved_inputs)

            effective_variables = dict(variables)
            effective_variables.update(all_inputs)

            request = _deep_render(dict(case.request), effective_variables, task.title)

            spec["case"] = {
                "case_id": case.case_id,
                "title": case.title,
                "precondition": case.preconditions,
                "request": request,
                "input_datas": [{"name": k, "value": v} for k, v in all_inputs.items()],
                "output_datas": case.output_datas,
                "expected": case.expected,
            }
            spec["_case_obj"] = case
        else:
            try:
                rel_path = str(Path(case.source_path).relative_to(project_dir))
            except ValueError:
                rel_path = case.source_path
            spec["case_id"] = case.case_id
            spec["case_title"] = case.title
            spec["case_relative_path"] = rel_path
            spec["input_datas"] = [
                {"name": i.get("name"), "value": i.get("value")}
                for i in task.input_datas
            ]
            spec["output_datas"] = task.output_datas
            spec["_case_obj"] = case

    return spec


def _deep_render(obj: Any, variables: dict[str, Any], task_title: str) -> Any:
    """递归渲染 dict / list / str 里的 {{变量}}（api task 用）。"""
    if isinstance(obj, str):
        return render_template(obj, variables)
    if isinstance(obj, dict):
        return {k: _deep_render(v, variables, task_title) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_deep_render(v, variables, task_title) for v in obj]
    return obj


def _assemble_loop_system_prompt(
    plan: Plan,
    extra_system_prompt: str,
    *,
    flow: Optional["Flow"] = None,
    case_flow: Optional["CaseFlow"] = None,
    flow_idx: int = 0,
    flow_total: int = 0,
) -> str:
    """loop 模式的 system_prompt：基础规则 + plan 元信息（+ 可选 flow 元信息）。

    6.0：强调 detail 是渲染好的（无 {{xxx}}），Agent 不需要做变量替换/抽取。
    6.2：新增 flow / case_flow 参数 —— 每个 flow 重新构造 Agent 时，
         提示 Agent 当前在第几个 flow，避免它误以为还有后续 flow。
    """
    parts: list[str] = [_BASE_SYSTEM_PROMPT]

    if extra_system_prompt:
        parts.append(
            "\n## 用户自定义提示（追加）\n" + extra_system_prompt
        )

    flow_meta = ""
    if flow is not None and case_flow is not None:
        flow_label = (
            f"Flow {flow_idx}/{flow_total}：" if flow_total > 1
            else "当前 Flow："
        )
        flow_meta = (
            f"\n## {flow_label}{flow.name or '?'}\n"
            f"- case_flow 标题：{case_flow.title or '?'}\n"
            f"- case_flow id：{case_flow.flow_id or '?'}\n"
            f"- case_flow 含 {len(case_flow.tasks)} 个 task\n"
        )

    parts.append(f"""

## 测试计划
- 计划 ID：`{plan.plan_id}`
- 计划名称：{plan.name}
- 执行环境：`{plan.environment_key}`
- 执行策略：{plan.execution_strategy}
{flow_meta}
## 执行方式
你只会**逐个**收到 task（每次 user 消息一个）。请按 user 消息指示执行当前 task，
执行后输出对应 `[OK] task=<标题>` 或 `[FAIL] task=<标题> reason=...`。

注意：
- detail 文本中的 `{{变量}}` 已被代码渲染成真实值，你不需要再替换
- 任务间的输出变量由 runner 自动从你的工具输出里抽取（按 task.output 的 regex），你不需要输出 `VAR xxx=yyy` 行
- 你收到的 task 只属于当前 Flow；runner 在跨 Flow 之间会重建 Agent 并清空 context，**不要预期后续还有别的 Flow**
""")

    return "".join(parts)


# ---------------------------------------------------------------------------
# 4.0 loop 模式：按 task 循环调 Agent
# ---------------------------------------------------------------------------


_OK_RE = re.compile(r"^\[OK\]\s+task=(.+?)\s*$")
_FAIL_RE = re.compile(r"^\[FAIL\]\s+task=(.+?)\s+reason=(.+?)\s*$")


def _parse_task_status(full_text: str, task_title: str) -> tuple[bool, Optional[str]]:
    """从 Agent 输出解析「当前 task 的结果」。

    规则：取**最后一个** [OK]/[FAIL] 行（Agent 可能重复输出或先 OK 再改口）。
      - [OK] task=<task_title> → (True, None)
      - [FAIL] task=<task_title> reason=... → (False, reason)
      - 其他（包含别的标题或不完整）→ (False, None) 表示不完整
    """
    last_ok = False
    last_fail_reason: Optional[str] = None
    seen_ok_for_this_task = False

    for line in full_text.split("\n"):
        line = line.strip()
        m = _OK_RE.match(line)
        if m:
            if m.group(1).strip() == task_title:
                last_ok = True
                last_fail_reason = None
                seen_ok_for_this_task = True
            continue
        m = _FAIL_RE.match(line)
        if m:
            title = m.group(1).strip()
            reason = m.group(2).strip()
            if title == task_title:
                last_ok = False
                last_fail_reason = reason

    if last_fail_reason is not None:
        return False, last_fail_reason
    if seen_ok_for_this_task and last_ok:
        return True, None
    return False, None


def _build_task_user_msg(
    task: Task,
    spec: dict[str, Any],
    idx: int,
    total: int,
    flow_context: dict[str, Any],
    project_dir: Path,
    progress: Optional[ProgressLogger] = None,
) -> str:
    """6.0 新版：用 flow_executor 渲染 input/detail，构造 user_msg。

    关键变化：
      - task.input 用 jinja2 渲染（用 flow_context）
      - task.detail 用 jinja2 渲染（用 rendered_input + flow_context）
      - 渲染后的 detail 直接交给 agent，没有 {{xxx}} 占位符
      - 5.0 兼容：task.input 为空时 fallback 到 task.input_datas（5.0 字段）
      - 5.0 兼容：task.detail 为空时 fallback 到 case yaml 的 steps
    """
    rendered_input = render_task_input(task, flow_context)

    case_obj = spec.get("_case_obj")
    rendered_detail = render_task_detail(task, rendered_input, flow_context, case=case_obj)

    parts: list[str] = [f"请执行 task {idx}/{total}：{task.title}\n"]
    parts.append(f"- 类型：`{task.kind}`\n")
    parts.append(f"- 用例 ID：`{task.source_id}`\n")

    if rendered_input:
        parts.append(
            f"- 输入参数（已渲染）：\n```json\n{json.dumps(rendered_input, ensure_ascii=False, indent=2)}\n```\n"
        )

    output_datas = spec.get("output_datas") or task.output_datas
    if output_datas:
        parts.append(
            f"- 输出变量（runner 会按 task.output 的 regex 从你的输出抽取）：\n```json\n"
            f"{json.dumps(output_datas, ensure_ascii=False, indent=2)}\n```\n"
        )

    # task.output 的 regex（让 Agent 知道变量长什么样，便于让工具输出匹配）
    if task.output:
        regex_lines = []
        for out_spec in task.output:
            regex_lines.append(f"  - `{out_spec.name}`: pattern=`{out_spec.pattern}` group={out_spec.group}")
        parts.append("- 输出抽取规则（re.search 第 N 个捕获组）：\n")
        parts.append("\n".join(regex_lines))
        parts.append("\n")

    # detail（已渲染后的执行指令）
    if rendered_detail:
        parts.append(f"\n## 执行步骤（已渲染，请严格按步骤执行）\n{rendered_detail}\n")
    else:
        # detail 为空：fallback 到 5.0 风格
        if task.kind == "api" and "case" in spec:
            c = spec["case"]
            parts.append(f"- 用例标题：{c['title']}\n")
            parts.append(f"- 前置：{c['precondition']}\n")
            parts.append(f"- 请求：\n```json\n{json.dumps(c['request'], ensure_ascii=False, indent=2)}\n```\n")
            if c.get("expected"):
                parts.append(
                    f"- 预期：\n```json\n{json.dumps(c['expected'], ensure_ascii=False, indent=2)}\n```\n"
                )
        elif task.kind in ("web", "app"):
            rel_path = spec.get("case_relative_path", "?")
            title = spec.get("case_title", "")
            parts.append(f"- 用例标题：{title}\n")
            parts.append(
                f"- 用例文件路径：`{rel_path}`（请用 Read 工具读 .yaml 拿 `case_content.steps`，"
                f"再按步骤调 `aiqe-web-cli` / `aiqe-android-cli` 执行）\n"
            )

    parts.append("""
---

完成后**必须**输出一行（runner 按这些行解析成败）：
- 成功：`[OK] task=<任务标题>`
- 失败：`[FAIL] task=<任务标题> reason=<一句话原因>`

不要再写思考 / 过渡语 / 重复解释。失败也要打 [FAIL] 一行，不要静默放弃。
""")
    return "".join(parts)


async def _run_agent_once(
    agent: Any,
    user_msg: Any,
    on_event: Optional[Callable[[str], None]],
    progress: Optional["ProgressLogger"] = None,
) -> EventSummary:
    """调 agent.reply_stream 一次，返回 EventSummary。"""
    events = agent.reply_stream(user_msg)
    debug = bool(progress.debug_enabled) if progress is not None else False
    use_color = bool(progress._use_color) if progress is not None else False
    return await summarize_stream_async(
        events,
        on_event=on_event,
        debug=debug,
        use_color=use_color,
    )


def _merge_summaries(a: EventSummary, b: EventSummary) -> EventSummary:
    """合并两次 agent 输出（用于续问）：full_text 拼接 + phase_log 拼接 + tool_calls 拼接。"""
    merged = EventSummary()
    merged.full_text = (a.full_text or "").rstrip() + "\n" + (b.full_text or "").lstrip()
    merged.phase_log = list(a.phase_log) + list(b.phase_log)
    merged.tool_calls = list(a.tool_calls) + list(b.tool_calls)
    return merged


# ---------------------------------------------------------------------------
# 6.5 汇总报告样式：极简表格
# ---------------------------------------------------------------------------


def _truncate_for_table(s: str, max_len: int = 60) -> str:
    """截断字符串用于表格 cell。含换行的也一并替换。"""
    s = s.replace("\n", " ").replace("\r", " ").replace("|", "\\|")
    if len(s) > max_len:
        return s[:max_len] + "…"
    return s


def _build_summary_linear(
    task_results: list[dict[str, Any]],
    flow_run_summaries: Optional[list[dict[str, Any]]] = None,
) -> list[str]:
    """构造 runner authoritative 的「线性」summary lines（6.5.1）。

    格式（多 flow）：
      ═══ Flow 1/2 · 用户登录全流程 ═══
        ✓  Task 1/7  获取登录账号信息
        ✓  Task 2/7  正常登录
        ✗  Task 5/7  用户名不存在  — jinja2 渲染失败（task='用户名不存在'）：'不存在账号' is undefined
        ⋯  Task 6-7  skipped (fail-fast)
        →  小结: 4/7 通过（fail-fast）

      ═══ Flow 2/2 · 登录成功 → 更新用户昵称 ═══
        ✓  Task 1/4  获取登录账号信息
        ✓  Task 2/4  生成动态新昵称
        ✗  Task 3/4  正常登录  — curl URL rejected...
        →  小结: 3/4 通过（fail-fast）

      DONE summary=7/11 通过（多 flow，2 个 flow，2 个 task FAIL）

    单 flow 时简化：省去 "Flow i/N" 标号
    """
    is_multi_flow = bool(flow_run_summaries and len(flow_run_summaries) > 1)
    flow_total = len(flow_run_summaries) if flow_run_summaries else 1
    flow_meta = {fs["flow_idx"]: fs for fs in (flow_run_summaries or [])}

    # 按 flow_idx 分组
    by_flow: dict[int, list[dict[str, Any]]] = {}
    for r in task_results:
        fi = r.get("flow_idx", 1)
        by_flow.setdefault(fi, []).append(r)

    lines: list[str] = []

    for fi in sorted(by_flow.keys()):
        results = by_flow[fi]
        meta = flow_meta.get(fi, {})
        flow_name = meta.get("flow_name", f"Flow {fi}")
        expected = meta.get("expected", len(results))
        ok_count = sum(1 for r in results if r["ok"])
        fail_count = expected - ok_count

        # flow 标题（包成 | ... | 让 extract_key_lines 当表格行保留）
        if is_multi_flow:
            lines.append(f"| ═══ Flow {fi}/{flow_total} · {flow_name} ═══ |")
        else:
            lines.append(f"| ═══ {flow_name} ═══ |")

        # task 列表（按 expected 的编号顺序，含 skipped 占位）
        executed_titles = {r["title"] for r in results}
        skipped_after_fail = expected - len(results)
        # 计算 skipped 区段
        if skipped_after_fail > 0:
            skip_start = len(results) + 1
            skip_end = expected
            if skip_start == skip_end:
                skip_label = f"Task {skip_start}/{expected}"
            else:
                skip_label = f"Task {skip_start}-{skip_end}/{expected}"
        else:
            skip_label = None

        # 跑过的 task
        for idx, r in enumerate(results, 1):
            symbol = "✓" if r["ok"] else "✗"
            reason = r.get("reason") if not r["ok"] else None
            reason_str = f"  — {_truncate_for_table(reason, 80)}" if reason else ""
            lines.append(f"| {symbol}  Task {idx}/{expected}  {r['title']}{reason_str} |")

        # skipped
        if skip_label and skipped_after_fail > 0:
            lines.append(f"| ⋯  {skip_label}  skipped (fail-fast: 首个 FAIL 已终止本 flow) |")

        # 小结
        if fail_count > 0:
            lines.append(f"| →  小结: {ok_count}/{expected} 通过（fail-fast） |")
        else:
            lines.append(f"| →  小结: {ok_count}/{expected} 通过 |")

        # flow 之间空行分隔
        if is_multi_flow and fi < flow_total:
            lines.append("")

    return lines


_OK_TASK_LINE_RE = re.compile(r"^\[OK\]\s+task=(.+)$")
_FAIL_TASK_LINE_RE = re.compile(r"^\[FAIL\]\s+task=(.+)$")


def _extract_agent_debug_lines(agent_full_text: str) -> list[str]:
    """从 agent full_text 抽出所有 [OK]/[FAIL] task= 行（保留供 debug）。

    runner 不解析这些行（runner 用 task_results 自己的结果作为权威），
    但用户想看到 agent 实际输出了什么——尤其当 agent 输出 case_title 混淆 task_title 时。
    """
    out: list[str] = []
    for line in agent_full_text.split("\n"):
        s = line.strip()
        if _OK_TASK_LINE_RE.match(s) or _FAIL_TASK_LINE_RE.match(s):
            out.append(s)
    return out


def _finalize_plan(
    summaries: list[EventSummary],
    task_results: list[dict[str, Any]],
    plan: Plan,
    expected_count: int,
    progress: Optional[ProgressLogger],
    flow_run_summaries: Optional[list[dict[str, Any]]] = None,
) -> tuple[EventSummary, Plan, int]:
    """汇总 loop 模式的最终 EventSummary（6.5.1：线性分段 + agent debug 折叠）。

    输出格式（多 flow）：
      ═══ Flow 1/2 · 用户登录全流程 ═══
        ✓  Task 1/7  获取登录账号信息
        ✓  Task 2/7  正常登录
        ✗  Task 5/7  用户名不存在  — jinja2 渲染失败...
        ⋯  Task 6-7  skipped (fail-fast)
        →  小结: 4/7 通过（fail-fast）

      ═══ Flow 2/2 · 登录成功 → 更新用户昵称 ═══
        ✓  Task 1/4  获取登录账号信息
        ...

      DONE summary=N/M 通过（多 flow，X 个 flow，Y 个 FAIL）

      # ── agent 重复 task= 输出（runner 不解析，仅供 debug）──
        [OK] task=xxx
        [FAIL] task=yyy reason=...

    关键：
      - runner authoritative 输出走线性分段；agent 重复 task= 行折叠到 debug 区
      - DONE 行保留旧格式（向后兼容 cli.extract_key_lines + pytest_integration）
      - 旧版（6.5.0）用 markdown 表格，但用户反馈太密看不清；6.5.1 改线性分段
      - 6.5.1 仍保留 ✓/✗ 在每行开头，让 cli._count_task_status_lines 的 WARN 逻辑还能工作
    """
    ok_count = sum(1 for r in task_results if r["ok"])
    fail_count = len(task_results) - ok_count
    fail_fast = any((not r["ok"]) and r.get("fail_fast", True) for r in task_results)

    # 1. Runner authoritative：线性分段
    summary_lines = _build_summary_linear(task_results, flow_run_summaries)

    # 2. DONE 行（保留 6.0/6.1 兼容格式 + 6.2 多 flow 小计）
    flow_total = len(flow_run_summaries) if flow_run_summaries else 1
    is_multi_flow = flow_total > 1

    if is_multi_flow:
        if fail_fast and fail_count > 0:
            done_line = (
                f"DONE summary={ok_count}/{len(task_results)} 通过"
                f"（多 flow，{flow_total} 个 flow，{fail_count} 个 task FAIL）"
            )
        else:
            done_line = (
                f"DONE summary={ok_count}/{len(task_results)} 通过"
                f"（多 flow，{flow_total} 个 flow）"
            )
    else:
        if fail_fast and fail_count > 0:
            done_line = (
                f"DONE summary={ok_count}/{len(task_results)} 通过"
                f"（fail-fast：第一个 FAIL 已终止 flow）"
            )
        else:
            done_line = f"DONE summary={ok_count}/{len(task_results)} 通过"
    summary_lines.append(done_line)

    # 3. agent 重复 task= 行 → debug 区（折叠在底，runner 不解析）
    agent_text_parts = [s.full_text for s in summaries if s.full_text]
    agent_full_text = "\n".join(agent_text_parts)
    debug_lines = _extract_agent_debug_lines(agent_full_text)
    # 去重 debug 行（保留首次出现的顺序）
    seen = set()
    deduped_debug = []
    for line in debug_lines:
        if line not in seen:
            seen.add(line)
            deduped_debug.append(line)

    if deduped_debug:
        summary_lines.append("")
        summary_lines.append("# ── agent 重复 task= 输出（runner 不解析，仅供 debug）──")
        # 把每行包成 `| ... |` 让 extract_key_lines 当成表格行保留
        for line in deduped_debug:
            summary_lines.append(f"| {line} |")

    full_text = "\n".join(summary_lines)

    summary = EventSummary()
    summary.full_text = full_text
    summary.tool_calls = [c for s in summaries for c in s.tool_calls]
    summary.phase_log = [p for s in summaries for p in s.phase_log]

    if progress:
        progress.step_done(
            "Agent 执行完成（plan 全部 flow）",
            f"flow {flow_total} 个，task {ok_count}/{len(task_results)} 通过，"
            f"共调工具 {len(summary.tool_calls)} 次",
        )
    return summary, plan, expected_count


# 6.2：保留旧名作为 alias（cli.py 注释里还提到这个名字）
_finalize_loop = _finalize_plan


# ---------------------------------------------------------------------------
# Per-task 上下文（6.1+ 用：让 allure 报告里展示 input/detail/output）
# ---------------------------------------------------------------------------


@dataclass
class TaskExecutionResult:
    """单个 task 的执行结果（含渲染后的 input / detail / 抽取的 output）。

    pytest_integration 用这个数据生成 allure 子步骤（input / detail / output）。
    """
    title: str
    kind: str
    ok: bool
    reason: Optional[str] = None
    # 6.0 渲染后的输入（用 jinja2 + flow_context）
    rendered_input: dict[str, str] = field(default_factory=dict)
    # 6.0 渲染后的执行详情（jinja2 渲染后的 detail 文本，含 {{ input.xxx }} 已替换）
    rendered_detail: str = ""
    # 6.0 抽取的输出变量（task.output 的 regex 抓 agent stdout 得到的 dict）
    extracted_output: dict[str, str] = field(default_factory=dict)
    # 输出变量对应的 output spec name（extracted_output 的 key 是 spec.name）
    output_specs: list = field(default_factory=list)  # list[TaskOutputSpec]


# ---------------------------------------------------------------------------
# 入口：run_plan_loop_stream / run_plan
# ---------------------------------------------------------------------------


async def _run_one_flow(
    plan: Plan,
    fr: "PlanFlowRef",
    flow_idx: int,
    flow_total: int,
    project_dir: Path,
    env_vars: dict[str, Any],
    extra_system_prompt: str,
    skills_dirs: Iterable[str],
    progress: Optional[ProgressLogger],
    on_agent_event: Optional[Callable[[str], None]],
    max_per_task_retries: int,
    *,
    bash_cwd: Optional[str] = None,
) -> tuple[list[EventSummary], list[dict[str, Any]], list[TaskExecutionResult], int]:
    """跑单个 flow：解析 → 建 agent → 跑 task。

    6.2 关键约束：
      - flow context 隔离：仅继承 env_vars（不继承其他 flow 的 dynamic-function 输出）
      - 每个 flow **重新构造一个 Agent**（system_prompt 含当前 flow 元信息）
      - 单 flow 内仍 fail-fast（首个 FAIL 终止本 flow；不影响后续 flow）

    Returns:
      (summaries, task_results, task_contexts, expected_count)
    """
    flow, case_flow, flow_context, task_specs = _build_flow_context(
        plan, fr, env_vars, project_dir, progress=progress,
        flow_idx=flow_idx, flow_total=flow_total,
    )
    expected_count = len(case_flow.tasks)

    if progress:
        progress.banner(
            f"Flow {flow_idx}/{flow_total} · {fr.name or fr.source_flow_file}",
            subtitle=(
                f"file={fr.source_flow_file}  sourceFlowId={fr.source_flow_id}  "
                f"task 数={expected_count}"
            ),
        )

    try:
        from agentscope.message import UserMsg
    except Exception as e:
        raise AgentImportError(str(e)) from e

    # 每个 flow 重新构造 Agent（user 需求：context 隔离 + Agent 隔离）
    if progress:
        progress.step_start(f"Flow {flow_idx}/{flow_total} · 构造 Agent（每个 flow 独立）")
    system_prompt = _assemble_loop_system_prompt(
        plan, extra_system_prompt,
        flow=flow, case_flow=case_flow,
        flow_idx=flow_idx, flow_total=flow_total,
    )
    agent, tool_count = build_agent(system_prompt, skills_dirs, bash_cwd=bash_cwd)
    if progress:
        progress.step_done(
            "Agent 构造完成",
            f"tools={tool_count}, model={_get_model_name()}, bash_cwd={bash_cwd or '<host>'}",
        )

    if progress:
        progress.banner(
            f"Flow {flow_idx}/{flow_total} · 开始循环执行 task（fail-fast）",
            subtitle=(
                f"共 {expected_count} 个 task；context 隔离（{len(flow_context)} 个起始变量，含 env vars）"
            ),
        )

    summaries: list[EventSummary] = []
    task_results: list[dict[str, Any]] = []
    task_contexts: list[TaskExecutionResult] = []

    for idx, (task, spec) in enumerate(zip(case_flow.tasks, task_specs), 1):
        if progress:
            progress.step_start(f"Task {idx}/{expected_count}: {task.title} ({task.kind})")

        # dynamic-function 已在 _build_flow_context 执行，记录 [OK] 后跳过 Agent
        if task.kind == "dynamic-function":
            if "error" in spec:
                reason = spec["error"]
                task_results.append({
                    "title": task.title,
                    "ok": False,
                    "reason": reason,
                    "fail_fast": True,
                })
                task_contexts.append(TaskExecutionResult(
                    title=task.title, kind=task.kind, ok=False, reason=reason,
                ))
                progress.step_fail(f"Task {idx}", reason)
                return summaries, task_results, task_contexts, expected_count
            outputs = spec.get("outputs", {})
            task_results.append({
                "title": task.title,
                "flow_idx": flow_idx,  # 6.5：分组到 flow
                "ok": True,
                "reason": None,
                "outputs": outputs,
            })
            task_contexts.append(TaskExecutionResult(
                title=task.title, kind=task.kind, ok=True,
                rendered_input={},
                rendered_detail=f"调用动态函数 {spec.get('dynamic_func_code', '?')}（子进程执行）",
                extracted_output={k: str(v) for k, v in outputs.items()},
                output_specs=list(task.output),
            ))
            progress.step_done(
                f"Task {idx}", f"dynamic-function 已执行 outputs={list(outputs.values())}"
            )
            continue

        # 普通 task（api / web / app）
        if "error" in spec:
            reason = spec["error"]
            task_results.append({
                "title": task.title,
                "flow_idx": flow_idx,  # 6.5：分组到 flow
                "ok": False,
                "reason": reason,
                "fail_fast": True,
            })
            task_contexts.append(TaskExecutionResult(
                title=task.title, kind=task.kind, ok=False, reason=reason,
            ))
            progress.step_fail(f"Task {idx}", reason)
            return summaries, task_results, task_contexts, expected_count

        # 6.0：用 flow_executor 渲染 user_msg（input/detail 都过 jinja2）
        # 同时记录渲染后的 input / detail 给 allure 报告用
        rendered_input_for_context: dict[str, str] = {}
        rendered_detail_for_context: str = ""
        try:
            rendered_input_for_context = render_task_input(task, flow_context)
            case_obj = spec.get("_case_obj")
            rendered_detail_for_context = render_task_detail(
                task, rendered_input_for_context, flow_context, case=case_obj,
            )
            if progress:
                # 6.2：input 渲染结果可见（之前只在 Task 1 的 detail 里能看到）
                _preview = ", ".join(
                    f"{k}={v[:30]!r}{'…' if len(v) > 30 else ''}"
                    for k, v in rendered_input_for_context.items()
                )
                if _preview:
                    progress.log(f"input 渲染后：{{ {_preview} }}", indent=1)
                if rendered_detail_for_context:
                    progress.log(
                        f"detail 渲染完成（{len(rendered_detail_for_context)} chars，前 60 字）："
                        f"{rendered_detail_for_context[:60]!r}{'…' if len(rendered_detail_for_context) > 60 else ''}",
                        indent=1,
                    )
            user_msg_content = _build_task_user_msg(
                task, spec, idx, expected_count, flow_context, project_dir, progress=progress,
            )
        except TemplateError as e:
            reason = f"jinja2 渲染失败（task='{task.title}'）：{e}"
            progress.step_fail(f"Task {idx}", reason)
            task_results.append({
                "title": task.title,
                "flow_idx": flow_idx,  # 6.5：分组到 flow
                "ok": False,
                "reason": reason,
                "fail_fast": True,
            })
            task_contexts.append(TaskExecutionResult(
                title=task.title, kind=task.kind, ok=False, reason=reason,
                rendered_input=rendered_input_for_context,
                rendered_detail=rendered_detail_for_context,
            ))
            return summaries, task_results, task_contexts, expected_count

        user_msg = UserMsg(name="user", content=user_msg_content)

        try:
            summary = await _run_agent_once(agent, user_msg, on_agent_event, progress)
        except KeyboardInterrupt:
            raise
        except Exception as e:
            progress.exception(f"Task {idx} Agent 调用失败", e)
            raise AgentCallFailed(str(e)) from e

        # 6.0：从 agent stdout 抽取 output 变量，写回 flow.context
        # 6.2：补 detail（hit/miss 总数）
        spec_count = len(task.output) if task.output else 0
        extracted = extract_outputs_unified(task, summary.full_text)
        if extracted:
            flow_context.update(extracted)
            if progress:
                ELLIPSIS = "…"
                parts = []
                for k, v in extracted.items():
                    short = v[:40]
                    if len(v) > 40:
                        short = short + ELLIPSIS
                    parts.append(f"{k}={short!r}")
                hit_miss = f"命中 {len(extracted)}/{spec_count} spec" if spec_count else f"命中 {len(extracted)}"
                progress.log(
                    f"output 抽取：{', '.join(parts)}（{hit_miss}）",
                    indent=1,
                )
        elif spec_count and progress:
            progress.log(
                f"output 抽取：未命中任何 spec（{spec_count} 个 spec 全部 miss，"
                f"可能 Agent 输出没匹配 regex）",
                indent=1,
            )

        # 解析 [OK]/[FAIL]
        ok, reason = _parse_task_status(summary.full_text, task.title)

        # 单 task 内的不完整 retry（最多 retry 一次）
        retries_left = max_per_task_retries
        while not ok and reason is None and retries_left > 0:
            retries_left -= 1
            progress.warn(
                f"Task {idx} 输出不完整（没看到 [OK]/[FAIL] task={task.title}），"
                f"retry 1 次",
                indent=1,
            )
            cont = UserMsg(
                name="user",
                content=(
                    f"你的上一次回复里没有看到 `[OK] task={task.title}` 或 "
                    f"`[FAIL] task={task.title} reason=...`。\n"
                    f"请**只输出**这两行之一（不要再写思考/重复解释）：\n"
                    f"- `[OK] task={task.title}`\n"
                    f"- `[FAIL] task={task.title} reason=<一句话原因>`"
                ),
            )
            try:
                new_summary = await _run_agent_once(agent, cont, on_agent_event, progress)
            except KeyboardInterrupt:
                raise
            except Exception as e:
                progress.exception(f"Task {idx} 续问失败", e)
                break
            if len(new_summary.full_text.strip()) < 5:
                progress.warn(
                    f"Task {idx} 续问后 Agent 几乎沉默（{len(new_summary.full_text.strip())} 字符），放弃 retry",
                    indent=1,
                )
                break
            summary = _merge_summaries(summary, new_summary)
            ok, reason = _parse_task_status(summary.full_text, task.title)
            if ok:
                new_extracted = extract_outputs_unified(task, summary.full_text)
                for k, v in new_extracted.items():
                    if k not in extracted:
                        extracted[k] = v
                flow_context.update({k: v for k, v in new_extracted.items() if k not in extracted})

        summaries.append(summary)
        task_results.append({
            "title": task.title,
            "flow_idx": flow_idx,  # 6.5：分组到 flow
            "ok": ok,
            "reason": reason,
            "fail_fast": True,
        })

        task_contexts.append(TaskExecutionResult(
            title=task.title, kind=task.kind, ok=ok, reason=reason,
            rendered_input=rendered_input_for_context,
            rendered_detail=rendered_detail_for_context,
            extracted_output=dict(extracted),
            output_specs=list(task.output),
        ))

        if ok:
            progress.step_done(f"Task {idx}", task.title)
        else:
            progress.step_fail(
                f"Task {idx}",
                reason or "Agent 输出不完整（无 [OK]/[FAIL] task=... 行）",
            )
            return summaries, task_results, task_contexts, expected_count

    return summaries, task_results, task_contexts, expected_count


async def run_plan_loop_stream(
    plan_id: str,
    project_dir: Path,
    extra_system_prompt: str = "",
    skills_dirs: Iterable[str] = (),
    progress: Optional[ProgressLogger] = None,
    on_agent_event: Optional[Callable[[str], None]] = None,
    max_per_task_retries: int = 1,
    flow_ref: Optional["PlanFlowRef"] = None,
    collect_task_contexts: bool = False,
) -> tuple[EventSummary, Plan, int, list[TaskExecutionResult]]:
    """6.2 主入口：按 plan.flows 依次跑每个 flow（每个 flow 1 个新 Agent + 隔离 context）。

    关键行为：
      - **多 flow**：当未指定 flow_ref 时，按 plan.flows 顺序跑全部 flow
      - **每 flow 独立 Agent + context**：跨 flow 不累积 dynamic-function 输出
      - **跨 flow fail-fast**：本 flow FAIL 立即终止本 flow（不影响后续 flow 启动），
        但汇总时整体 plan fail-fast（首个 FAIL 视为 plan fail）
      - **pytest 兼容**：当指定 flow_ref 时，只跑该 flow（pytest 模式：每个 pytest case
        单独调一次 run_plan，每个 case 只跑自己那个 flow）

    Returns:
      (summary, plan, expected_task_count, task_contexts)
    """
    if progress is None:
        progress = ProgressLogger(enabled=False)

    set_dynamic_debug(progress.debug_enabled)

    # 1. 加载 plan（一次）
    progress.step_start(f"加载 plan: {plan_id}")
    plan = load_plan(plan_id, project_dir)
    if not plan.flows:
        raise PlanParseError(plan.source_path, "plan.flows 为空")

    # 6.3：Bash 工具的 cwd 默认设到 project_dir.parent
    # （让 Write 写的 req.json 等相对路径文件能被 Bash 找到）
    bash_cwd = str(project_dir.parent.resolve())

    # 6.2：决定要跑哪些 flow
    target_flows: list["PlanFlowRef"] = [flow_ref] if flow_ref else list(plan.flows)

    # env vars（plan 级共享；flow context 从这里复制起点）
    env_vars = load_env_vars(plan.environment_key, project_dir)

    progress.step_done(
        f"加载 plan: {plan.name}",
        f"id={plan.plan_id}, flows={len(plan.flows)}（本轮跑 {len(target_flows)} 个）, "
        f"env={plan.environment_key or '<无>'}",
    )
    progress.step_done(
        f"加载环境变量 ({plan.environment_key or '<无>'})",
        f"{len(env_vars)} vars",
    )

    # 6.2：plan 包含哪些 flow 清单（解决「日志不全」问题）
    if len(target_flows) > 1 or len(plan.flows) > 1:
        names = [f.name or f.source_flow_file for f in target_flows]
        progress.log(
            f"plan 包含 {len(plan.flows)} 个 flow（本轮按顺序跑：{' / '.join(names)}）",
            indent=1,
        )
        progress.log(
            f"多 flow 策略：每个 flow 独立构造 Agent + 隔离 context（不累积动态输出）",
            indent=1,
        )

    # 2. 按顺序跑每个 flow
    all_summaries: list[EventSummary] = []
    all_task_results: list[dict[str, Any]] = []
    all_task_contexts: list[TaskExecutionResult] = []
    expected_task_count_total = 0
    flow_run_summaries: list[dict[str, Any]] = []

    for flow_idx, fr in enumerate(target_flows, 1):
        progress.banner(
            f"═══ Flow {flow_idx}/{len(target_flows)} ═══",
            subtitle=f"{fr.name or fr.source_flow_file}（file={fr.source_flow_file}）",
        )
        try:
            summaries, task_results, task_contexts, expected_count = await _run_one_flow(
                plan=plan,
                fr=fr,
                flow_idx=flow_idx,
                flow_total=len(target_flows),
                project_dir=project_dir,
                env_vars=env_vars,
                extra_system_prompt=extra_system_prompt,
                skills_dirs=skills_dirs,
                progress=progress,
                on_agent_event=on_agent_event,
                max_per_task_retries=max_per_task_retries,
                bash_cwd=bash_cwd,
            )
        except AgentCallFailed:
            # Agent 调用失败：单 flow 终止，整个 plan 也终止（保留 6.0 fail-fast 语义）
            progress.step_fail(
                f"Flow {flow_idx}/{len(target_flows)}",
                "Agent 调用失败（详见上面异常）",
            )
            break

        all_summaries.extend(summaries)
        all_task_results.extend(task_results)
        all_task_contexts.extend(task_contexts)
        expected_task_count_total += expected_count
        ok_count = sum(1 for r in task_results if r["ok"])
        flow_run_summaries.append({
            "flow_idx": flow_idx,
            "flow_name": fr.name or fr.source_flow_file,
            "expected": expected_count,
            "ok": ok_count,
            "failed": expected_count - ok_count,
        })
        progress.step_done(
            f"Flow {flow_idx}/{len(target_flows)} 完成",
            f"{ok_count}/{expected_count} 通过（fail-fast 模式下可能 < {expected_count}）",
        )

    # 3. 跨 flow 汇总
    summary, plan, _expected = _finalize_plan(
        all_summaries, all_task_results, plan,
        expected_task_count_total, progress, flow_run_summaries,
    )
    return summary, plan, expected_task_count_total, all_task_contexts


def _get_model_name() -> str:
    """从 .env 读模型名（用于进度日志）。失败也不影响主流程。"""
    try:
        env = load_env()
        return str(env.get("OPENAI_MODEL_NAME") or "?")
    except Exception:
        return "?"


def run_plan(
    plan_id: str,
    project_dir: Path,
    extra_system_prompt: str = "",
    skills_dirs: Iterable[str] = (),
    progress: Optional[ProgressLogger] = None,
    on_agent_event: Optional[Callable[[str], None]] = None,
    max_per_task_retries: int = 1,
    flow_ref: Optional["PlanFlowRef"] = None,
    collect_task_contexts: bool = False,
) -> tuple[EventSummary, Plan, int, list[dict[str, Any]]]:
    """同步入口（6.0 loop 模式 + flow 强约束；6.1 返回 per-task 上下文）。

    返回 4-tuple：
      - summary: EventSummary（Agent 输出汇总）
      - plan: Plan dataclass
      - expected_task_count: 期望 task 数
      - task_contexts: list[dict]，每个 task 的 input/detail/output 渲染/抽取结果
        （pytest_integration 用这个数据生成 allure 子步骤）

    6.1 重要：task_contexts 总是返回 **dict 列表**（不是 TaskExecutionResult dataclass），
    这样测试文件可以用 `ctx["title"]` 形式访问，且可以直接 json.dumps 序列化。
    """
    summary, plan, expected_count, task_contexts_raw = asyncio.run(
        run_plan_loop_stream(
            plan_id,
            project_dir,
            extra_system_prompt,
            skills_dirs,
            progress=progress,
            on_agent_event=on_agent_event,
            max_per_task_retries=max_per_task_retries,
            flow_ref=flow_ref,
            collect_task_contexts=collect_task_contexts,
        )
    )
    # 6.1：把 TaskExecutionResult 转成 dict（测试文件用 ctx["title"] 访问）
    task_contexts: list[dict[str, Any]] = []
    for t in task_contexts_raw:
        task_contexts.append({
            "title": t.title,
            "kind": t.kind,
            "ok": t.ok,
            "reason": t.reason,
            "rendered_input": dict(t.rendered_input),
            "rendered_detail": t.rendered_detail,
            "extracted_output": dict(t.extracted_output),
            "output_specs": [
                {"name": s.name, "pattern": s.pattern, "group": s.group}
                for s in t.output_specs
            ],
        })

    if not collect_task_contexts:
        # 兼容 5.0 调用方：返回 3-tuple（向后兼容）
        return summary, plan, expected_count  # type: ignore[return-value]
    return summary, plan, expected_count, task_contexts
