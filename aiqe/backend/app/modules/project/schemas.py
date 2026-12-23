"""project 模块的 Pydantic schemas"""
from typing import Optional, Literal

from pydantic import BaseModel, ConfigDict, Field


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    makeDefault: bool = False
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=2000)


class ProjectUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=2000)
    is_active: Optional[bool] = None


class ProjectOut(BaseModel):
    id: str
    name: str
    description: Optional[str] = ""
    workspacePath: str = ""
    workspaceLabel: str = ""
    isActive: bool
    isDefault: bool
    role: str = ""
    memberCount: int = 0
    createdAt: int
    updatedAt: int

    @classmethod
    def from_row(cls, row: dict) -> "ProjectOut":
        return cls(
            id=row["id"],
            name=row["name"],
            role=row.get("role", ""),
            memberCount=row.get("member_count", 0),
            description=row.get("description") or "",
            workspacePath=row.get("workspace_path") or "",
            workspaceLabel=row.get("workspace_label") or "",
            isActive=bool(row.get("is_active", 0)),
            isDefault=bool(row.get("is_default", 0)),
            createdAt=int(row["created_at"]),
            updatedAt=int(row["updated_at"]),
        )
