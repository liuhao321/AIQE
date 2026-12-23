"""Flow 执行器（Phase 6 核心）。

6.0 新增模块。把 5.0「每个 task 一次 UserMsg」改成「代码侧强约束」：

  - 每个 task = input / detail / output 三段式
  - 代码用 jinja2 渲染 task.input（用 flow.context）
  - 代码用 jinja2 渲染 task.detail（输入 = rendered_input + context）
  - 把渲染后的 detail 交给 agent 严格执行
  - 代码用 regex 从 agent stdout 抽取 task.output 定义的变量，写回 flow.context

flow.context（dict）生命周期：
  1. 初始化：env vars + 动态函数输出（5.0 沿用 build_execution_context 的 variables）
  2. 每个 task 执行完后：output spec 匹配 → context[name] = value
  3. 后续 task 用更新后的 context 渲染 input / detail

为什么独立模块：
  - runner.py 主调度（loop + Agent 调用 + fail-fast）保持 4.0 / 5.0 设计
  - flow_executor 只负责「变量渲染 + 抽取」，是 task 级别的细节
  - 单测方便：直接喂 dict 测 jinja2 渲染 / regex 抽取逻辑，不用 mock Agent

设计取舍：
  - jinja2 用 StrictUndefined：变量缺失就抛错（避免静默用空字符串）
  - 5.0 兼容：task.input 没填时，fallback 到 task.input_datas（值是 `{{xxx}}` 模板）
  - 5.0 兼容：task.output 没填时，fallback 到扫 agent stdout 里的 `VAR xxx=yyy` 行
  - 5.0 兼容：task.detail 没填时，fallback 到 case yaml 的 steps
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

from jinja2 import Environment, StrictUndefined, TemplateError

from .schema import Case, Task, TaskOutputSpec


# ---------------------------------------------------------------------------
# Jinja2 environment
# ---------------------------------------------------------------------------


_JINJA_ENV = Environment(
    undefined=StrictUndefined,
    autoescape=False,                # 中文/JSON 内容多，不要 HTML 转义
    keep_trailing_newline=True,
)


def render_jinja2(template_str: str, context: dict[str, Any]) -> str:
    """用 jinja2 渲染模板字符串。StrictUndefined → 缺失变量立刻抛。

    Returns:
        渲染后的字符串。

    Raises:
        TemplateError: jinja2 语法错 / 变量缺失 / 其他渲染错
    """
    if not template_str:
        return template_str
    template = _JINJA_ENV.from_string(template_str)
    return template.render(**context)


# ---------------------------------------------------------------------------
# 输入渲染
# ---------------------------------------------------------------------------


def render_task_input(task: Task, context: dict[str, Any]) -> dict[str, str]:
    """渲染 task.input（jinja2 模板），返回 {name: 渲染值}。

    6.0：优先用 task.input；为空时 fallback 到 task.input_datas（5.0 字段，
    value 是 `{{xxx}}` 模板字符串）。

    注意：返回的是「已渲染」的值，下游可以安全当字符串用，不需要再处理模板。
    """
    if task.input:
        return {name: render_jinja2(tpl, context) for name, tpl in task.input.items()}
    # fallback 5.0：把 input_datas 转成 {name: value}，value 本身可能是模板
    return {
        item["name"]: render_jinja2(item.get("value") or "", context)
        for item in task.input_datas
        if item.get("name")
    }


def render_task_detail(
    task: Task,
    rendered_input: dict[str, str],
    context: dict[str, Any],
    case: Optional[Case] = None,
) -> str:
    """渲染 task.detail，返回完整 prompt 文本。

    优先级：
      1. task.detail 显式（jinja2 模板；可用 {{input.xxx}} / {{xxx}}）
      2. case.steps（case_content.steps，list[str]），拼接后整体再 jinja2 渲染
      3. 都没有 → 空字符串（调用方负责 fallback）

    Jinja2 渲染时同时提供 rendered_input（命名空间 input）和 context（裸 key）。
    """
    # 选 detail 源
    if task.detail:
        raw_detail = task.detail
    elif case and case.steps:
        raw_detail = "\n".join(f"- {step}" for step in case.steps)
    else:
        return ""

    # jinja2 渲染：context 里 input 命名空间 + 顶层 context 平铺
    render_context = dict(context)
    render_context["input"] = rendered_input
    return render_jinja2(raw_detail, render_context)


# ---------------------------------------------------------------------------
# 输出抽取（regex）
# ---------------------------------------------------------------------------


@dataclass
class ExtractedOutput:
    """output spec 匹配结果。"""
    name: str
    value: Optional[str]    # 匹配到的值；没匹配到是 None
    matched: bool           # 是否匹配到
    pattern: str
    group: int


def extract_outputs(text: str, output_specs: list[TaskOutputSpec]) -> list[ExtractedOutput]:
    """从 agent stdout 里用 regex 抽取多个变量。

    每个 spec 取第一个 match（re.search），捕获组从 1 开始（spec.group 默认 1）。
    """
    results: list[ExtractedOutput] = []
    for spec in output_specs:
        if not spec.pattern:
            continue
        try:
            m = re.search(spec.pattern, text)
        except re.error as e:
            results.append(ExtractedOutput(
                name=spec.name, value=None, matched=False,
                pattern=spec.pattern, group=spec.group,
            ))
            continue
        if m is None:
            results.append(ExtractedOutput(
                name=spec.name, value=None, matched=False,
                pattern=spec.pattern, group=spec.group,
            ))
            continue
        try:
            value = m.group(spec.group)
        except (IndexError, error):  # group index 超出
            value = m.group(0) if m.lastindex else None
        results.append(ExtractedOutput(
            name=spec.name, value=value, matched=value is not None,
            pattern=spec.pattern, group=spec.group,
        ))
    return results


_VAR_LINE_RE = re.compile(r"^VAR\s+(\S+)\s*=\s*(.+?)\s*$")


def extract_var_lines(text: str) -> dict[str, str]:
    """5.0 fallback：从 agent stdout 抓 `VAR name=value` 行（每行一条，去重保留最后一次）。"""
    out: dict[str, str] = {}
    for line in text.split("\n"):
        m = _VAR_LINE_RE.match(line.strip())
        if m:
            out[m.group(1).strip()] = m.group(2).strip()
    return out


def extract_outputs_unified(task: Task, agent_text: str) -> dict[str, str]:
    """统一入口：优先用 task.output（6.0 spec），fallback 到 VAR 行（5.0 方式）。

    返回 {name: value} dict，调用方直接 update 到 flow.context。
    """
    if task.output:
        results = extract_outputs(agent_text, task.output)
        return {r.name: r.value for r in results if r.matched and r.value is not None}
    return extract_var_lines(agent_text)


# ---------------------------------------------------------------------------
# 辅助：把 5.0 input_datas 转成 6.0 input（用户辅助工具）
# ---------------------------------------------------------------------------


def migrate_5_to_6_task(task: Task) -> dict[str, Any]:
    """诊断辅助：把 5.0 task 字段映射成 6.0 字段。

    返回 dict 不修改 task；调用方参考决定是否升级 yaml。
    """
    return {
        "title": task.title,
        "kind": task.kind,
        "input_from_5": task.input_datas,
        "input_v6": task.input or {
            item["name"]: item.get("value", "")
            for item in task.input_datas
        },
        "detail_v6": task.detail or "<未填，runner fallback 到 case yaml 的 steps>",
        "output_v6": [
            {"name": s.name, "pattern": s.pattern, "group": s.group}
            for s in task.output
        ] or "<未填，runner fallback 到 VAR 行>",
    }
