from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Channel = Literal["web", "app", "api"]
Kind = Literal["manual", "web", "app", "api"]


class CaseIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=1, max_length=180, pattern=r"^[^\r\n]+$")
    module: str = Field(default="", max_length=64, pattern=r"^[\w一-龥 ()-]*$")
    nodeId: str = Field(default="", max_length=40)
    requirement: str = Field(default="", pattern=r"^(REQ-[0-9A-F]{12})?$")
    priority: Literal["P0", "P1", "P2", "P3"] = "P1"
    precondition: str = Field(default="", max_length=4000)
    steps: str = Field(default="", max_length=20000)
    expected: str = Field(min_length=1, max_length=10000)
    target: str = Field(default="", max_length=1500, pattern=r"^[^\r\n]*$")
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"] = "GET"
    headers: dict[str, str] = Field(default_factory=dict, max_length=100)
    params: dict[str, str] = Field(default_factory=dict, max_length=100)
    body: dict[str, str] = Field(default_factory=dict, max_length=100)
    result: Literal["pending", "passed", "failed", "blocked"] = "pending"
    revision: str = ""

    @model_validator(mode="after")
    def check_keys(self):
        for entries in (self.headers, self.params, self.body):
            if any(not key.strip() for key in entries):
                raise ValueError("参数名不能为空")
        return self


class Proposal(BaseModel):
    requirement: str = Field(pattern=r"^REQ-[0-9A-F]{12}$")
    version: str = Field(pattern=r"^[a-f0-9]{32}$")
    cases: list[CaseIn] = Field(min_length=1, max_length=30)


class Review(BaseModel):
    action: Literal["approve", "dismiss"]
    case: CaseIn | None = None


class PlanIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    environment: str = Field(min_length=1, max_length=64)
    ids: list[str] = Field(min_length=1, max_length=100)

