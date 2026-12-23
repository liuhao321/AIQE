"""统一错误类型 + 面向用户的中文友好提示（Phase 3）。

相比 2.0 增加了计划 / flow / case / 动态函数 / 变量相关的错误类型。
"""

from __future__ import annotations


class CliError(Exception):
    """所有 CLI 可见错误的基类。"""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message

    def __str__(self) -> str:
        return self.message


class MissingConfig(CliError):
    def __init__(self, missing: list[str]) -> None:
        joined = " / ".join(missing)
        super().__init__(
            f"缺少环境变量：{joined}。\n"
            "请在当前目录的 .env 文件里配置以下三项：\n"
            "  OPENAI_API_KEY=sk-xxx\n"
            "  OPENAI_BASE_URL=http://your-llm-gateway/v1\n"
            "  OPENAI_MODEL_NAME=your-model-name\n"
            "（真实环境变量优先于 .env。）"
        )


class AgentImportError(CliError):
    def __init__(self, detail: str) -> None:
        super().__init__(
            f"无法导入 agentscope：{detail}\n请先安装：`pip install agentscope`"
        )


class AgentCallFailed(CliError):
    def __init__(self, detail: str) -> None:
        super().__init__(f"Agent 调用失败：{detail}")


class SkillsDirNotFound(CliError):
    def __init__(self, path: str) -> None:
        super().__init__(f"--skills-dir 路径不存在或不是目录：{path}")


class SkillFileReadFailed(CliError):
    def __init__(self, path: str, detail: str) -> None:
        super().__init__(f"读取 skill 文件失败：{path}（{detail}）")


# ---------------------------------------------------------------------------
# Phase 3 新增：测试计划相关
# ---------------------------------------------------------------------------


class ProjectDirNotFound(CliError):
    """--project-dir 指定的路径不存在 / 不是目录。"""

    def __init__(self, path: str) -> None:
        super().__init__(
            f"--project-dir 路径不存在或不是目录：{path}\n"
            "提示：项目目录应该包含 AI-自动化测试计划/AI-自动化测试编排/AI-自动化测试用例/"
            "AI-动态函数管理/AI-环境变量/ 子目录（v2 规范）。"
        )


class PlanNotFound(CliError):
    """--plan-id 找不到对应的测试计划 yaml 文件。"""

    def __init__(self, plan_id: str, plan_dir: str) -> None:
        super().__init__(
            f"在 {plan_dir} 下找不到测试计划：{plan_id}\n"
            f"查找规则：{plan_id}.yaml 或 文件名包含 {plan_id}。"
        )


class PlanParseError(CliError):
    """YAML 解析失败（格式错 / 缺必填字段）。"""

    def __init__(self, path: str, detail: str) -> None:
        super().__init__(f"解析失败：{path}\n  原因：{detail}")


class FlowNotFound(CliError):
    """plan 引用了一个找不到的 flow 文件。"""

    def __init__(self, plan_id: str, flow_file: str) -> None:
        super().__init__(
            f"测试计划 {plan_id} 引用了找不到的流程文件：{flow_file}"
        )


class CaseNotFound(CliError):
    """flow 里的 task 引用了找不到的 case 文件。"""

    def __init__(self, flow_file: str, case_id: str) -> None:
        super().__init__(
            f"流程 {flow_file} 引用了找不到的用例编号：{case_id}"
        )


class DynamicFuncError(CliError):
    """加载 / 执行动态函数失败。"""

    def __init__(self, detail: str) -> None:
        super().__init__(f"动态函数执行失败：{detail}")


class VariableMissing(CliError):
    """flow 里的 task 输入参数引用了上游 task 没输出的变量。"""

    def __init__(self, var_name: str, task_title: str) -> None:
        super().__init__(
            f"任务「{task_title}」引用了未定义的变量：{var_name}\n"
            "请检查上游任务的输出数据是否包含此变量。"
        )
