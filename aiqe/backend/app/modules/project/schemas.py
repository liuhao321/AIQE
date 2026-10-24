"""project 模块的 Pydantic schemas"""
from typing import Optional

from pydantic import BaseModel, Field


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    workspace_path: Optional[str] = Field(default=None, max_length=500)
    description: Optional[str] = Field(default=None, max_length=2000)


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    workspace_path: Optional[str] = Field(default=None, max_length=500)
    description: Optional[str] = Field(default=None, max_length=2000)
    is_active: Optional[bool] = None


class ProjectOut(BaseModel):
    id: str
    name: str
    description: Optional[str] = ""
    workspacePath: str = ""
    isActive: bool
    isDefault: bool
    createdAt: int
    updatedAt: int

    @classmethod
    def from_row(cls, row: dict) -> "ProjectOut":
        return cls(
            id=row["id"],
            name=row["name"],
            description=row.get("description") or "",
            workspacePath=row.get("workspace_path") or "",
            isActive=bool(row.get("is_active", 0)),
            isDefault=bool(row.get("is_default", 0)),
            createdAt=int(row["created_at"]),
            updatedAt=int(row["updated_at"]),
        )
