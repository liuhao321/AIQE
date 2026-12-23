"""prompt_center 模块的 Pydantic schemas（请求 / 响应）

约定（与项目其它模块一致）：
- **请求体字段用 snake_case**（name / content），响应体才转 camelCase。
- 响应统一包在 `{ok, message, data}` 里（见 app/common/response.py）。

注意：schema 只做**类型**校验，长度 / 非空 / 唯一性等业务校验放在 service 层。
原因是 `middleware/error_handler.py` 把通用字段名 `name` 翻译成「姓名」
（用户模块专用），在 schema 层报错会出现「姓名长度不能少于 1 个字符」这种
驴唇不对马嘴的提示；放到 service 层可以给出「请输入提示词名称」这种准确文案。
"""
from typing import Optional

from pydantic import BaseModel, Field

# 列表里「内容摘要」的最大长度
SUMMARY_MAX_LEN = 60

# 业务上限（service 层校验，错误文案更准确）
MAX_NAME_LEN = 100
MAX_CONTENT_LEN = 50000
# 分类名长度上限
MAX_CATEGORY_LEN = 50


def summarize(content: str | None, limit: int = SUMMARY_MAX_LEN) -> str:
    """把提示词正文压成一行摘要（换行/多余空白折叠，超长截断）"""
    text = " ".join((content or "").split())
    if len(text) <= limit:
        return text
    return text[:limit] + "…"


class PromptCreate(BaseModel):
    """新增提示词（具体校验见 service.create_prompt）"""

    name: str = Field(default="", description="提示词名称")
    content: str = Field(default="", description="提示词内容")
    category: str = Field(default="", description="分类（需求 / 测试 / 自动化 / 数据与工具 ...）")


class PromptUpdate(BaseModel):
    """编辑提示词（只更新传入的字段；具体校验见 service.update_prompt）"""

    name: Optional[str] = Field(default=None, description="提示词名称")
    content: Optional[str] = Field(default=None, description="提示词内容")
    category: Optional[str] = Field(default=None, description="分类")


class PromptOut(BaseModel):
    """提示词输出"""

    id: str
    name: str
    content: str
    category: str
    contentSummary: str
    createdAt: int
    updatedAt: int

    @classmethod
    def from_row(cls, row: dict) -> "PromptOut":
        content = row.get("content") or ""
        return cls(
            id=row["id"],
            name=row.get("name") or "",
            content=content,
            category=row.get("category") or "",
            contentSummary=summarize(content),
            createdAt=int(row.get("created_at") or 0),
            updatedAt=int(row.get("updated_at") or 0),
        )
