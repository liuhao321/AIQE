"""user 模块的 Pydantic schemas"""
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.modules.auth.schemas import UserOut


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=20, pattern=r"^[a-zA-Z0-9_]+$")
    password: str = Field(..., min_length=6, max_length=30)
    name: str = Field(..., min_length=1, max_length=20)
    phone: str = Field(default="", max_length=11)
    role: str = Field(..., min_length=1, max_length=20)
    status: str = Field(default="enabled", pattern=r"^(enabled|disabled)$")


class UserUpdate(BaseModel):
    """所有字段可选（编辑时部分更新）"""
    name: Optional[str] = Field(default=None, min_length=1, max_length=20)
    phone: Optional[str] = Field(default=None, max_length=11)
    role: Optional[str] = Field(default=None, min_length=1, max_length=20)
    status: Optional[str] = Field(default=None, pattern=r"^(enabled|disabled)$")
    password: Optional[str] = Field(default=None, min_length=6, max_length=30)

    @field_validator("status")
    @classmethod
    def _check_status(cls, v):
        if v is not None and v not in ("enabled", "disabled"):
            raise ValueError("status 必须是 enabled 或 disabled")
        return v


class ResetPasswordReq(BaseModel):
    new_password: str = Field(..., min_length=6, max_length=30)


class ListUsersResp(BaseModel):
    rows: list[UserOut]
    total: int
    page: int
    pageSize: int


class RoleItem(BaseModel):
    value: str
    label: str
