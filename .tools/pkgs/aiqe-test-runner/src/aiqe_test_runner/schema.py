"""测试计划 / 流程 / 用例 / 任务的 dataclass 定义（v2 规范）。

参考真实项目 D:\\Code\\AIQECourse\\Phase2\\示例项目-读书屋\\ 的格式：
- 英文 key（id / title / type / source_id / input_datas / output_datas）
- 半角冒号
- task 类型：dynamic-function / api（未来可能加 app / web）
- 变量占位符：{{变量名}}（{{api_project_url}} 来自环境变量；{{登录Token}} 来自上游 task 输出）
- 动态函数：源文件顶部 # AIQE_DYNAMIC_FUNCTION_META 注释提供元数据，
  入口函数叫 execute(**kwargs)

6.0 起 task 新增 input/detail/output 三段式：
- input: dict（key 是参数名，value 是 jinja2 模板；代码用 flow.context 渲染）
- detail: str（jinja2 模板；代码渲染后交给 agent 严格执行）
- output: list[TaskOutputSpec]（每个 spec 含 name + pattern + group；代码从 agent stdout 抽取）
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Case:
    """单个测试用例（AI-自动化测试用例/{case_type}/{group}/{case_title}.yaml）。

    case 文件内部用 case_id / case_type / case_priority / case_title / case_content /
    input_datas / output_datas / expected / updated_at。
    """
    case_id: str
    title: str
    case_type: str = ""              # api / app / web
    priority: str = ""
    preconditions: str = ""          # case_precondition
    request: dict[str, Any] = field(default_factory=dict)        # case_content.request
    steps: list[str] = field(default_factory=list)              # 6.0 新增：case_content.steps
    input_datas: list[dict[str, str]] = field(default_factory=list)
    output_datas: list[dict[str, str]] = field(default_factory=list)
    expected: list[str] = field(default_factory=list)
    updated_at: str = ""
    source_path: str = ""


@dataclass
class DynamicFuncSpec:
    """动态函数调用规范（flow 的 dynamic-function 类型任务）。

    flow 里的写法：
      - title: 生成用户昵称
        type: dynamic-function
        source_id: generate_nickname
        output_datas:
          - name: 新昵称
            value: new_nickname
    """
    func_code: str                   # 函数唯一标识，对应 .py 顶部 AIQE_DYNAMIC_FUNCTION_META 里的 function_code
    output_keys: dict[str, str] = field(default_factory=dict)
    # 上面例子里就是 {"新昵称": "new_nickname"}


@dataclass
class ApiTaskSpec:
    """api 类型任务的执行规范（flow 的 api 任务）。"""
    source_id: str                    # 引用哪个 case
    input_datas: list[dict[str, str]] = field(default_factory=list)
    output_datas: list[dict[str, str]] = field(default_factory=list)


@dataclass
class TaskOutputSpec:
    """6.0 新增：定义从 agent stdout 抽取的变量规则。

    runner 在 agent 执行完后，对 full_text 用 pattern (re.search) 找第一个 match，
    取第 group 个捕获组（默认 1）作为变量值，写入 flow.context[name]。

    例：
      output:
        - name: 登录Token
          pattern: 'Token[=:]\\s*(\\S+)'
          group: 1
    """
    name: str           # 中文变量名 → flow.context key
    pattern: str        # 正则表达式（必须含至少一个 capture group）
    group: int = 1      # 第几个 capture group（默认 1）


@dataclass
class Task:
    """flow 里的一个任务。

    4.0 起所有 kind 都共用 source_id / input_datas / output_datas 三个字段：
      - dynamic-function: source_id == dynamic_func.func_code
      - api / web / app:    source_id == case_id
    这样 runner 不用区分 kind 就能拿到必要的元数据（之前 web/app 的 source_id
    被丢掉了，只能让 Agent 自己去 read 文件——4.0 也仍然允许 Agent 读 case 文件
    拿步骤，只是把入口信息暴露出来了）。

    6.0 起新增三段式 input/detail/output：
      - input:  dict[str, str]，key 是参数名，value 是 jinja2 模板（用 flow.context 渲染）
      - detail: str，jinja2 模板（渲染后交给 agent 严格执行；缺省时 fallback 到 case yaml 的 steps）
      - output: list[TaskOutputSpec]，每个 spec 是「从 agent stdout 抽取变量」规则

    为保持 5.0 兼容，input_datas / output_datas 仍可使用：runner 自动 fallback。
    """
    title: str
    kind: str                         # dynamic-function / api / app / web / 未知
    source_id: str = ""               # 任务的 source_id（case_id 或 func_code）
    input_datas: list[dict[str, str]] = field(default_factory=list)   # 5.0 兼容
    output_datas: list[dict[str, str]] = field(default_factory=list)  # 5.0 兼容
    dynamic_func: DynamicFuncSpec | None = None
    api: ApiTaskSpec | None = None

    # 6.0 新增：input/detail/output 三段式
    input: dict[str, str] = field(default_factory=dict)
    detail: str = ""
    output: list[TaskOutputSpec] = field(default_factory=list)


@dataclass
class CaseFlow:
    """编排文件里的单个流程（一个编排 yaml 可以含多个 case_flow）。"""
    flow_id: str
    title: str
    priority: str = ""
    tags: list[str] = field(default_factory=list)
    tasks: list[Task] = field(default_factory=list)


@dataclass
class Flow:
    """一个编排文件（AI-自动化测试编排/{flow_id}.yaml）。"""
    name: str = ""
    priority: str = ""
    tags: list[str] = field(default_factory=list)
    case_flows: list[CaseFlow] = field(default_factory=list)
    source_path: str = ""


@dataclass
class PlanFlowRef:
    """plan meta 里的单个 flow 引用（dict 也行，单独 dataclass 让 schema 更明确）。"""
    source_flow_id: str = ""
    source_flow_file: str = ""
    name: str = ""
    source_flow_name: str = ""     # 6.1.2：meta.yaml 里的 sourceFlowName（中文业务名）
    priority: str = ""
    tags: list[str] = field(default_factory=list)


@dataclass
class Plan:
    """一个测试计划（AI-自动化测试计划/{plan-id}/meta.yaml）。"""
    plan_id: str
    name: str
    priority: str = ""
    environment_key: str = ""         # 关联到 AI-环境变量/{environmentKey}/
    execution_strategy: str = "serial"
    flows: list[PlanFlowRef] = field(default_factory=list)
    created_at: str = ""
    source_path: str = ""
