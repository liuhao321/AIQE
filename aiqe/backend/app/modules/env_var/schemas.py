"""env_var 模块的请求 / 响应模型"""
from typing import Optional

from pydantic import BaseModel, Field


class EnvVarCreate(BaseModel):
    key: str = Field(..., min_length=1, max_length=64,
                     pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    description: str = Field("", max_length=500)
    value: str = Field("")


class EnvVarOut(BaseModel):
    key: str
    description: str
    value: str

    @classmethod
    def from_var(cls, key: str, var) -> "EnvVarOut":
        if isinstance(var, dict):
            return cls(
                key=key,
                description=var.get("description", "") or "",
                value="" if var.get("value") is None else str(var["value"]),
            )
        return cls(key=key, description="", value="" if var is None else str(var))


class BulkItem(BaseModel):
    key: str = Field(..., min_length=1, max_length=64,
                     pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    description: str = Field("", max_length=500)
    value: str = Field("")


class BulkCreate(BaseModel):
    items: list[BulkItem] = Field(..., min_length=1, max_length=200)
