"""把 Skill 中心的技能解析成 AgentScope 的 Skill

Skill 中心存的是：

    <workspace>/.aiqe/skills/<name>/SKILL.md   （YAML frontmatter + Markdown 正文）

AgentScope 的 `Skill` 是一个**数据类**（name / description / dir / markdown /
updated_at），不是「加载器」—— 所以这里直接构造对象，
**只装智能体绑定的那些技能**（项目里没绑的技能一律不装）。

> 为什么不直接用 AgentScope 的 `LocalSkillLoader`：
> 它要求 frontmatter 里同时有 name 和 description，缺 description 就跳过；
> 而 Skill 中心允许说明为空（会写成 `description: ''`），
> 直接用会让绑定的技能「凭空消失」。
> 这里复用 Skill 中心的解析（`get_skill`）—— 说明为空时它会回退到正文首行摘要，
> 保证「绑了就一定装得上」。
"""
from __future__ import annotations

from agentscope.skill import Skill

from app.core.exceptions import BizException
from app.modules.skill_center import _paths as skill_paths
from app.modules.skill_center import service as skill_service


def build_skills(workspace_path: str, names: list[str]) -> tuple[list[Skill], list[str]]:
    """按绑定的 Skill 名称列表构造 Skill 对象

    Args:
        workspace_path: 项目工作空间（Skill 都在 `<ws>/.aiqe/skills/` 下）
        names: 智能体绑定的 Skill 名称列表

    Returns:
        (skills, missing)
        - skills：构造成功的技能（AgentScope 的 Skill 对象）
        - missing：工作空间里已经不存在的技能名（技能被删了，但绑定记录还在）
    """
    skills: list[Skill] = []
    missing: list[str] = []

    for name in names:
        try:
            item = skill_service.get_skill(workspace_path, name)
        except BizException:
            # 技能被删了 / 名字不合法 → 记下来，不影响其它技能
            missing.append(name)
            continue

        skills.append(
            Skill(
                name=item.get("name") or name,
                description=item.get("description") or "",
                dir=str(skill_paths.skill_dir(workspace_path, name)),
                markdown=item.get("content") or "",
                updated_at=float(item.get("updatedAt") or 0) / 1000,
            ),
        )

    return skills, missing
