"""skill_center 模块的 Pydantic schemas（请求 / 响应）"""
from typing import Optional

from pydantic import BaseModel, Field


class SkillCreate(BaseModel):
    """新增 Skill"""

    name: str = Field(..., min_length=1, max_length=100, description="Skill 名称（作为目录名）")
    description: str = Field("", max_length=500, description="说明（一句话）")
    content: str = Field("", max_length=200000, description="SKILL.md 正文（Markdown）")


class SkillUpdate(BaseModel):
    """保存 Skill（改说明 + 正文）"""

    description: str = Field("", max_length=500, description="说明（一句话）")
    content: str = Field("", max_length=200000, description="SKILL.md 正文（Markdown）")


class SkillOut(BaseModel):
    """Skill 列表项 / 卡片"""

    name: str
    description: str
    updatedAt: int
    path: str
    hasSkillFile: bool
    fileCount: int

    @classmethod
    def from_dict(cls, d: dict) -> "SkillOut":
        return cls(
            name=d["name"],
            description=d.get("description") or "",
            updatedAt=int(d.get("updatedAt") or 0),
            path=d.get("path") or "",
            hasSkillFile=bool(d.get("hasSkillFile")),
            fileCount=int(d.get("fileCount") or 0),
        )


class SkillDetailOut(SkillOut):
    """Skill 详情

    - content：SKILL.md **正文**（已剥离 frontmatter）→ 编辑器里改的就是它
    - raw：SKILL.md **全文**（含 frontmatter）→ 原文预览
    - frontmatter：解析出的元信息（保存时原样保留，只覆盖 name / description）
    """

    content: str = ""
    raw: str = ""
    frontmatter: dict = {}

    @classmethod
    def from_dict(cls, d: dict) -> "SkillDetailOut":
        base = SkillOut.from_dict(d).model_dump()
        return cls(
            **base,
            content=d.get("content") or "",
            raw=d.get("raw") or "",
            frontmatter=d.get("frontmatter") or {},
        )
