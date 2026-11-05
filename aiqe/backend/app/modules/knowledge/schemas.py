"""knowledge 模块的 Pydantic schemas（请求 / 响应）"""
from pydantic import BaseModel, Field


class KnowledgeMkdirIn(BaseModel):
    """新建文件夹

    注意：字段名用 `folder_name` 而不是 `name` ——
    `error_handler._FIELD_NAMES` 会把通用字段名 `name` 翻译成「姓名」，
    报错会变成「姓名长度不能少于 1 个字符」这种错位提示。
    真正的合法性校验放在 service 层（错误信息更准确）。
    """

    parent_path: str = Field(
        default="",
        max_length=500,
        description="父目录（相对 AI-知识库 根；空串 = 知识库根目录）",
    )
    folder_name: str = Field(
        default="",
        max_length=100,
        description="新建的文件夹名（合法性校验在 service 层）",
    )
