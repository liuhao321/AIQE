"""environment 模块的请求 / 响应模型"""
from pydantic import BaseModel, Field


class EnvironmentCreate(BaseModel):
    copyStructureFrom: str | None = Field(None, max_length=64, pattern=r"^[A-Za-z]+$")
    key: str = Field(..., min_length=1, max_length=64, pattern=r"^[A-Za-z]+$",
                     description="仅允许英文字母，将作为文件夹名（唯一）")
    name: str = Field(..., min_length=1, max_length=64, description="环境名称")
    description: str = Field("", max_length=500, description="用途说明")


class EnvironmentUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=64)
    description: str | None = Field(None, max_length=500)
    enabled: bool | None = Field(None, description="是否启用；默认环境不可设为 false")


class EnvironmentOut(BaseModel):
    key: str
    name: str
    description: str
    enabled: bool
    isDefault: bool
    varCount: int = 0
    updatedAt: int

    @classmethod
    def from_meta(cls, key: str, meta: dict, var_count: int = 0) -> "EnvironmentOut":
        return cls(
            key=key,
            name=meta.get("name", key),
            description=meta.get("description", ""),
            enabled=bool(meta.get("enabled", True)),
            isDefault=bool(meta.get("is_default", False)),
            varCount=var_count,
            updatedAt=int(meta.get("updated_at", 0)),
        )
