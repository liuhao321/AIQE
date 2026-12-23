"""测试计划 / 流程 / 用例 / 环境变量的加载器（v2 规范）。

参考真实项目 D:\\Code\\AIQECourse\\Phase2\\示例项目-读书屋\\：

目录布局：
  {project_dir}/
  ├── AI-自动化测试计划/{plan-id}/meta.yaml     ← 输入：plan
  ├── AI-自动化测试编排/{flow_file}.yaml         ← plan 引用
  ├── AI-自动化测试用例/{case_type}/{group}/{case_title}.yaml
  ├── AI-动态函数管理/{group}/{func_file}.py    ← execute(**kwargs) + AIQE_DYNAMIC_FUNCTION_META 注释
  └── AI-环境变量/{env_name}/env_var.yaml        ← 由 plan.environmentKey 决定加载哪个

YAML 格式（v2）：
  - 英文 key（id/title/type/source_id/input_datas/output_datas）
  - 半角冒号（直接 PyYAML 默认 loader 就能解析）
  - 变量占位符：{{变量名}}（{{api_project_url}} 来自环境变量；{{登录Token}} 来自上游 task 输出）
  - task 类型：dynamic-function / api / web / app
  - case 输出用 JSONPath（$.data.token）

6.0 起 task 新增 input/detail/output 三段式（jinja2 渲染）：
  input:  dict，key 是参数名，value 是 jinja2 模板（用 flow.context 渲染）
  detail: str，jinja2 模板（渲染后交给 agent 严格执行；缺省 fallback 到 case yaml 的 steps）
  output: list[{name, pattern, group}]，从 agent stdout 抽取的变量规则

动态函数（dynamic-function 类型 task）走 `dynamic.call_dynamic_func_subprocess`
子进程执行；本文件只负责解析 plan / flow / case / env_var。

设计：
  - load_plan / load_flow / load_case / load_env_vars 是各自独立的加载函数
  - case 按 case_id 反查：扫描 AI-自动化测试用例/ 下所有 yaml，建立 case_id → file_path 索引
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from .errors import (
    CaseNotFound,
    FlowNotFound,
    PlanParseError,
    VariableMissing,
)
from .schema import (
    ApiTaskSpec,
    Case,
    CaseFlow,
    DynamicFuncSpec,
    Flow,
    Plan,
    PlanFlowRef,
    Task,
    TaskOutputSpec,
)


# ---------------------------------------------------------------------------
# Plan
# ---------------------------------------------------------------------------


def load_plan(plan_id: str, project_dir: Path) -> Plan:
    """加载 {project_dir}/AI-自动化测试计划/{plan_id}/meta.yaml。

    plan_id 可以是完整目录名（带 plan-web-20260921-...-xxx 前缀），也可以是后缀模糊匹配。
    """
    plan_dir = project_dir / "AI-自动化测试计划"
    if not plan_dir.is_dir():
        raise PlanParseError(
            str(plan_dir),
            f"找不到测试计划目录（期望：{plan_dir}）",
        )

    candidates = [
        plan_dir / plan_id / "meta.yaml",
    ]
    if not (plan_dir / plan_id / "meta.yaml").is_file():
        # 模糊匹配：找以 plan_id 结尾的子目录
        for d in sorted(plan_dir.iterdir()):
            if d.is_dir() and d.name.endswith(plan_id):
                candidates.append(d / "meta.yaml")

    for p in candidates:
        if p.is_file():
            data = _load_yaml(p)
            if not isinstance(data, dict):
                raise PlanParseError(str(p), "顶层不是 key-value 结构")
            return _parse_plan(data, p)

    raise PlanParseError(
        str(plan_dir),
        f"在 AI-自动化测试计划/ 下找不到任何匹配 {plan_id} 的目录",
    )


def _parse_plan(data: dict, path: Path) -> Plan:
    flows_raw = data.get("flows") or []
    flows: list[PlanFlowRef] = []
    for f in flows_raw:
        if not isinstance(f, dict):
            continue
        flows.append(PlanFlowRef(
            source_flow_id=str(f.get("sourceFlowId") or ""),
            source_flow_file=str(f.get("sourceFlowFile") or ""),
            name=str(f.get("name") or ""),
            source_flow_name=str(f.get("sourceFlowName") or ""),
            priority=str(f.get("priority") or ""),
            tags=list(f.get("tags") or []),
        ))

    return Plan(
        plan_id=str(data.get("id") or ""),
        name=str(data.get("name") or ""),
        priority=str(data.get("priority") or ""),
        environment_key=str(data.get("environmentKey") or ""),
        execution_strategy=str(data.get("executionStrategy") or "serial"),
        flows=flows,
        created_at=str(data.get("created_at") or ""),
        source_path=str(path),
    )


# ---------------------------------------------------------------------------
# Flow
# ---------------------------------------------------------------------------


def load_flow(flow_ref: PlanFlowRef, project_dir: Path) -> Flow:
    """加载 {project_dir}/AI-自动化测试编排/{flow_ref.source_flow_file}。"""
    flow_file = flow_ref.source_flow_file
    if not flow_file:
        raise FlowNotFound(flow_ref.source_flow_id or "?", "<missing sourceFlowFile>")

    path = project_dir / "AI-自动化测试编排" / flow_file
    if not path.is_file():
        raise FlowNotFound(flow_ref.source_flow_id or "?", flow_file)

    data = _load_yaml(path)
    if not isinstance(data, dict):
        raise PlanParseError(str(path), "顶层不是 key-value 结构")

    case_flows_raw = data.get("case_flows") or []
    case_flows: list[CaseFlow] = []
    for cf in case_flows_raw:
        if not isinstance(cf, dict):
            continue
        tasks_raw = cf.get("tasks") or []
        tasks = [_parse_task(t) for t in tasks_raw]
        case_flows.append(CaseFlow(
            flow_id=str(cf.get("id") or ""),
            title=str(cf.get("title") or ""),
            priority=str(cf.get("priority") or ""),
            tags=list(cf.get("tags") or []),
            tasks=tasks,
        ))

    tags = data.get("tags") or []
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.strip("[]").split(",") if t.strip()]

    return Flow(
        name=str(data.get("name") or ""),
        priority=str(data.get("priority") or ""),
        tags=list(tags),
        case_flows=case_flows,
        source_path=str(path),
    )


def _parse_task(data: dict) -> Task:
    if not isinstance(data, dict):
        return Task(title=str(data), kind="未知")

    title = str(data.get("title") or "")
    kind = str(data.get("type") or "").strip()
    source_id = str(data.get("source_id") or "")

    # 所有 kind 都填 input_datas / output_datas / source_id（4.0 起共用）
    raw_input = data.get("input_datas") or []
    raw_output = data.get("output_datas") or []
    task_input_datas = [
        {"name": str(i.get("name") or ""), "value": str(i.get("value") or "")}
        for i in raw_input if isinstance(i, dict)
    ]
    task_output_datas = [
        {"name": str(o.get("name") or ""), "value": str(o.get("value") or "")}
        for o in raw_output if isinstance(o, dict)
    ]

    # 6.0 新增：解析 input/detail/output 三段式
    v6_input_raw = data.get("input") or {}
    v6_input = {str(k): str(v) for k, v in v6_input_raw.items()} if isinstance(v6_input_raw, dict) else {}

    v6_detail = str(data.get("detail") or "")

    v6_output_raw = data.get("output") or []
    v6_output = []
    if isinstance(v6_output_raw, list):
        for item in v6_output_raw:
            if not isinstance(item, dict):
                continue
            v6_output.append(TaskOutputSpec(
                name=str(item.get("name") or ""),
                pattern=str(item.get("pattern") or ""),
                group=int(item.get("group") or 1),
            ))

    # 5.0 → 6.0 自动兼容：output_datas: [{name, value: "data.token"}] 自动转成
    # output: [{name, pattern: 'name=\$\.data\.token\s+value=(\S+)'}]
    # 跳过 dynamic-function（它的 output_datas 是 name→key 映射，不是 regex 抽取规则）
    if not v6_output and raw_output and kind != "dynamic-function":
        for o in raw_output:
            if not isinstance(o, dict):
                continue
            name = str(o.get("name") or "")
            value = str(o.get("value") or "")
            if not name or not value:
                continue
            # value 是 JSONPath（可带或不带 $ 前缀），例如 "data.token" 或 "$.data.token"
            # aiqe-api-cli extract 输出格式：[OK] extract: name=$.data.token value=<token>
            normalized = value.lstrip("$.")
            pattern = rf'name=\$\.{re.escape(normalized)}\s+value=(\S+)'
            v6_output.append(TaskOutputSpec(
                name=name,
                pattern=pattern,
                group=1,
            ))

    if kind == "dynamic-function":
        # output_keys: 中文名 → 英文 key（业务函数返回 dict 的真实 key）
        output_keys: dict[str, str] = {}
        for item in raw_output:
            if isinstance(item, dict):
                output_keys[str(item.get("name") or "")] = str(item.get("value") or "")
        return Task(
            title=title,
            kind=kind,
            source_id=source_id,
            input_datas=task_input_datas,
            output_datas=task_output_datas,
            input=v6_input,
            detail=v6_detail,
            output=v6_output,
            dynamic_func=DynamicFuncSpec(
                func_code=source_id,
                output_keys=output_keys,
            ),
        )
    elif kind == "api":
        return Task(
            title=title,
            kind=kind,
            source_id=source_id,
            input_datas=task_input_datas,
            output_datas=task_output_datas,
            input=v6_input,
            detail=v6_detail,
            output=v6_output,
            api=ApiTaskSpec(
                source_id=source_id,
                input_datas=task_input_datas,
                output_datas=task_output_datas,
            ),
        )
    else:
        # web / app / 其他：保留 source_id + input/output，runner 4.0 会用它构造 user msg
        return Task(
            title=title,
            kind=kind or "未知",
            source_id=source_id,
            input_datas=task_input_datas,
            output_datas=task_output_datas,
            input=v6_input,
            detail=v6_detail,
            output=v6_output,
        )


# ---------------------------------------------------------------------------
# Case：扫盘 + 按 case_id 反查
# ---------------------------------------------------------------------------


_CASE_INDEX: dict[str, Path] = {}     # 全局缓存：case_id -> file path
_CASE_INDEX_ROOT: Path | None = None  # 索引对应的 project_dir


def _build_case_index(project_dir: Path) -> dict[str, Path]:
    """扫一遍 {project}/AI-自动化测试用例/ 下所有 yaml，按 case_id 索引。

    同一个 project_dir 只扫一次（用 _CASE_INDEX_ROOT 缓存）。
    """
    global _CASE_INDEX, _CASE_INDEX_ROOT
    if _CASE_INDEX_ROOT == project_dir and _CASE_INDEX:
        return _CASE_INDEX

    _CASE_INDEX = {}
    _CASE_INDEX_ROOT = project_dir
    case_root = project_dir / "AI-自动化测试用例"
    if not case_root.is_dir():
        return _CASE_INDEX

    for p in case_root.rglob("*.yaml"):
        try:
            data = _load_yaml(p)
        except PlanParseError:
            continue
        if isinstance(data, dict):
            cid = str(data.get("case_id") or "")
            if cid:
                _CASE_INDEX[cid] = p

    return _CASE_INDEX


def load_case(source_id: str, project_dir: Path) -> Case:
    """按 case_id 反查 case 文件并解析。

    注意：flow 的 source_id = case 文件内部的 case_id，不是文件名。
    启动时会扫一遍 AI-自动化测试用例/ 建立索引。
    """
    index = _build_case_index(project_dir)
    path = index.get(source_id)
    if path is None:
        raise CaseNotFound(str(project_dir / "AI-自动化测试用例"), source_id)

    data = _load_yaml(path)
    if not isinstance(data, dict):
        raise PlanParseError(str(path), "顶层不是 key-value 结构")

    return _parse_case(data, path)


def _parse_case(data: dict, path: Path) -> Case:
    content = data.get("case_content") or {}
    request = content.get("request") if isinstance(content, dict) else {}

    # 6.0 新增：解析 case_content.steps（list[str]）
    raw_steps = content.get("steps") if isinstance(content, dict) else None
    if raw_steps is None:
        steps = []
    elif isinstance(raw_steps, list):
        steps = [str(s) for s in raw_steps]
    elif isinstance(raw_steps, str):
        steps = [s.strip() for s in raw_steps.split("\n") if s.strip()]
    else:
        steps = []

    input_datas = data.get("input_datas") or []
    output_datas = data.get("output_datas") or []

    expected = data.get("expected") or []
    if isinstance(expected, str):
        expected = [s.strip() for s in expected.split("\n") if s.strip()]

    return Case(
        case_id=str(data.get("case_id") or ""),
        title=str(data.get("case_title") or ""),
        case_type=str(data.get("case_type") or ""),
        priority=str(data.get("case_priority") or ""),
        preconditions=str(data.get("case_precondition") or ""),
        request=request if isinstance(request, dict) else {},
        steps=steps,    # 6.0 新增
        input_datas=[{"name": str(i.get("name") or ""), "value": str(i.get("value") or "")} for i in input_datas if isinstance(i, dict)],
        output_datas=[{"name": str(o.get("name") or ""), "value": str(o.get("value") or "")} for o in output_datas if isinstance(o, dict)],
        expected=list(expected),
        updated_at=str(data.get("updated_at") or ""),
        source_path=str(path),
    )


# ---------------------------------------------------------------------------
# 环境变量
# ---------------------------------------------------------------------------


def load_env_vars(environment_key: str, project_dir: Path) -> dict[str, Any]:
    """加载 {project}/AI-环境变量/{environment_key}/env_var.yaml。

    返回扁平 dict（key 是 env var 名，value 是字面值）。
    """
    if not environment_key:
        return {}
    env_file = project_dir / "AI-环境变量" / environment_key / "env_var.yaml"
    if not env_file.is_file():
        return {}    # 缺失静默返回空 dict（环境变量是可选的）
    data = _load_yaml(env_file) or {}
    if not isinstance(data, dict):
        return {}
    # 把所有标量值转成 str（YAML 里可能是 int / bool，统一当 string 用）
    out: dict[str, Any] = {}
    for k, v in data.items():
        if isinstance(v, (str, int, float, bool)):
            out[str(k)] = v
        else:
            out[str(k)] = str(v)
    return out


# ---------------------------------------------------------------------------
# 变量替换
# ---------------------------------------------------------------------------


_VAR_RE = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")


def render_template(text: str, variables: dict[str, Any], *, strict: bool = False) -> str:
    """把 `{{变量名}}` 替换成 variables[变量名] 的值。

    strict=True 时找不到抛 VariableMissing；
    strict=False 时找不到就保留原样 `{{变量名}}`，让 Agent 在运行时处理
    （典型场景：api task 的输出变量要等上一个 task 跑完才能知道）。
    """
    def repl(m: re.Match) -> str:
        name = m.group(1).strip()
        if name in variables:
            return str(variables[name])
        if strict:
            raise VariableMissing(name, "<template>")
        return m.group(0)  # 保留原样

    return _VAR_RE.sub(repl, text)


def resolve_inputs(
    input_datas: list[dict[str, str]],
    variables: dict[str, Any],
    task_title: str,
) -> dict[str, str]:
    """对 task 的 input_datas 做变量替换。

    缺失变量**不抛错**（保留 {{xxx}} 原样），因为 api task 的输出变量要等
    上游 task 实际跑完才能拿到，必须保留占位符让 agent 在运行时抽取。
    """
    out: dict[str, str] = {}
    for item in input_datas:
        name = item.get("name") or ""
        value = item.get("value") or ""
        out[name] = render_template(value, variables, strict=False)
    return out


# ---------------------------------------------------------------------------
# 底层 YAML 加载
# ---------------------------------------------------------------------------


def _load_yaml(path: Path) -> Any:
    """读 YAML 文件，UTF-8 优先 / GBK 兜底。

    v2 规范全部用半角冒号，不需要 normalize。
    """
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        text = path.read_text(encoding="gbk")
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise PlanParseError(str(path), str(e)) from e
