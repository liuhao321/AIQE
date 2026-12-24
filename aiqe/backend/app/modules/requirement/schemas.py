from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Attachment(BaseModel):
    prototype: bool = False
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    name: str = Field(min_length=1, max_length=180)


class Requirement(BaseModel):
    files: list[Attachment] = Field(default_factory=list, max_length=8)
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=30000)
    acceptance: str = Field(default="", max_length=16000)
    priority: Literal["P0", "P1", "P2", "P3"] = "P1"
    status: Literal["draft", "ready", "testing", "done", "archived"] = "draft"
    nodeId: str = Field(default="", max_length=40)
    review: dict | None = None
    menu: str = Field(default="", max_length=80)
    module: str = Field(default="", max_length=80)
    feature: str = Field(default="", max_length=80)


class Revision(Requirement):
    version: str = Field(pattern=r"^[0-9a-f]{32}$")


class Record(Revision):
    id: str = Field(pattern=r"^REQ-[0-9A-F]{12}$")
    createdAt: int
    updatedAt: int
