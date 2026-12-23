"""工具集合（Phase 3 收口）。

agentscope 2.0 内置 6 件工具： Bash / Read / Write / Edit / Glob / Grep。
第 7 件 DynamicFunctionTool 来自 `dynamic_function.py`（动态方法执行角色），
工具实现归 dynamic_function.py 管，但注册入口（这里）统一收口，
避免再出现「tools.py 加了工具但 Agent 没装上」的 drift。

工具注册入口：
  build_toolkit() 返回 BuiltToolkit（toolkit 实例 + tool_names tuple），
  调用方可以拿到真实工具数与名字。后续再加工具只需改这一处。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable


@dataclass
class BuiltToolkit:
    """build_toolkit() 返回值：实际 Toolkit 实例 + 工具名元数据。"""

    toolkit: Any
    tool_names: tuple[str, ...]

    @property
    def tool_count(self) -> int:
        return len(self.tool_names)

    def summary(self) -> str:
        """给 progress logger 用：'7 (bash/.../run_dynamic_function)'。"""
        return f"{self.tool_count} ({'/'.join(self.tool_names)})"


def build_toolkit(
    skills_dirs: Iterable[str] = (),
    *,
    bash_cwd: str | None = None,
) -> BuiltToolkit:
    """构造 agentscope Toolkit：内置 6 件工具 + DynamicFunctionTool + skill loader。

    agentscope 的 Toolkit(skills_or_loaders=...) 会自动把内置的 SkillViewer
    加进工具集 —— 这样 Agent 看到 system_prompt 里有可用 skill 时，会先
    调用 SkillViewer 读全文，再按 skill 的指示干活。

    Args:
        skills_dirs: skill 加载目录列表
        bash_cwd: Bash 工具的工作目录（6.3 起：默认 = project_dir.parent），
                  让 Write 写的相对路径（如 req.json）跟 Bash 调 aiqe-api-cli
                  时的 cwd 一致，避免 agent 在 cmd.exe 下用相对路径找不到文件

    Returns:
        BuiltToolkit: 实际 Toolkit 实例 + 工具名元数据（用于 progress 日志）。

    Raises:
        AgentImportError: agentscope 未安装或版本不兼容。
    """
    try:
        from agentscope.tool import Bash, Edit, Glob, Grep, Read, Toolkit, Write
    except Exception as e:
        from .errors import AgentImportError
        raise AgentImportError(str(e)) from e

    from .dynamic_function import DynamicFunctionTool
    from .skills import build_skill_loaders

    # 6.3：把 Bash 工具的 cwd 显式设到 project_dir.parent（runner 传入），
    # 让 Write 工具写的相对路径文件能被 Bash 工具找到
    bash_kwargs = {"cwd": bash_cwd} if bash_cwd else {}

    tools = [
        Bash(**bash_kwargs),
        Read(), Write(), Edit(), Glob(), Grep(),
        DynamicFunctionTool(),   # 来自 dynamic.py（动态方法执行角色）
    ]
    loaders = build_skill_loaders(skills_dirs)
    toolkit = Toolkit(
        tools=tools,
        skills_or_loaders=loaders if loaders else None,
    )
    return BuiltToolkit(
        toolkit=toolkit,
        tool_names=tuple(t.name for t in tools),
    )