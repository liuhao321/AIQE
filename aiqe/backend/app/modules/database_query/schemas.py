from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

Driver = Literal["mysql", "postgresql"]


class Condition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: str = Field(min_length=1, max_length=128)
    op: Literal["eq", "ne", "gt", "lt", "ge", "le", "contains", "null", "notNull"]
    value: str = Field(default="", max_length=2000)


class QuerySpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    table: str = Field(min_length=1, max_length=128)
    columns: list[str] = Field(min_length=1, max_length=100)
    filters: list[Condition] = Field(default_factory=list, max_length=20)
    join: Literal["AND", "OR"] = "AND"
    order: str = Field(default="", max_length=128)
    direction: Literal["ASC", "DESC"] = "ASC"
    page: int = Field(default=1, ge=1, le=10000)
    size: int = Field(default=25, ge=1, le=100)
