"""model_center 模块的 Pydantic schemas（请求 / 响应）"""
from typing import Optional

from pydantic import BaseModel, Field


class ModelCreate(BaseModel):
    """新增模型配置"""

    name: str = Field(..., min_length=1, max_length=100, description="名称（给用户看，如 GPT-4）")
    provider: str = Field(..., min_length=1, max_length=50, description="接口类型，如 openai")
    model_code: str = Field(..., min_length=1, max_length=100, description="模型代码，如 gpt-4")
    base_url: str = Field("", max_length=500, description="接口 base_url")
    api_key: str = Field("", max_length=500, description="密钥")


class ModelUpdate(BaseModel):
    """编辑模型配置（全部可选；api_key 传空 = 保持原值）"""

    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    provider: Optional[str] = Field(default=None, min_length=1, max_length=50)
    model_code: Optional[str] = Field(default=None, min_length=1, max_length=100)
    base_url: Optional[str] = Field(default=None, max_length=500)
    api_key: Optional[str] = Field(default=None, max_length=500)


class ModelOut(BaseModel):
    """模型配置输出（**永远不含 api_key 明文**）"""

    id: str
    name: str
    provider: str
    modelCode: str
    baseUrl: str
    apiKeyMasked: str
    hasApiKey: bool
    isDefault: bool
    createdAt: int
    updatedAt: int

    @classmethod
    def from_row(cls, row: dict, masked: str = "") -> "ModelOut":
        return cls(
            id=row["id"],
            name=row.get("name") or "",
            provider=row.get("provider") or "",
            modelCode=row.get("model_code") or "",
            baseUrl=row.get("base_url") or "",
            apiKeyMasked=masked,
            hasApiKey=bool((row.get("api_key") or "").strip()),
            isDefault=bool(row.get("is_default", 0)),
            createdAt=int(row.get("created_at") or 0),
            updatedAt=int(row.get("updated_at") or 0),
        )
