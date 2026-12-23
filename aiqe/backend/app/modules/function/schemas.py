"""function 模块的请求 / 响应模型"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

# ---------- 参数 ----------
ParamType = Literal["string", "number", "boolean", "object", "array"]
ValueSource = Literal["const", "env"]


class ParamItem(BaseModel):
    code: str = Field(..., min_length=1, max_length=64, pattern=r"^[A-Za-z_][A-Za-z0-9_]*$",
                      description="参数代码（英文/数字/下划线，开头不能是数字）")
    name: str = Field("", max_length=64, description="参数名称")
    type: ParamType = Field("string", description="参数类型")
    required: bool = Field(True, description="是否必填")
    default: Optional[str] = Field(None, description="默认值（字符串形式，由执行入口解析）")
    description: str = Field("", max_length=500, description="说明")
    testValue: Optional[str] = Field(None, description="测试值（数据来源为常量时使用）")
    # 数据来源：const = 直接用 testValue 常量；env = 引用环境变量（{{VAR_NAME}} 占位）
    valueSource: ValueSource = Field("const", description="数据来源")
    valueRef: Optional[str] = Field(None, description="引用的环境变量名（仅在 valueSource=env 时有效）")


# ---------- 输出 ----------
OutputType = Literal["string", "number", "boolean", "object", "array", "any"]


class OutputItem(BaseModel):
    code: str = Field(..., min_length=1, max_length=64, pattern=r"^[A-Za-z_][A-Za-z0-9_]*$",
                      description="输出标识（英文/数字/下划线，开头不能是数字）")
    name: str = Field("", max_length=64, description="输出名称")
    type: OutputType = Field("any", description="输出类型")
    description: str = Field("", max_length=500, description="说明")


# ---------- 函数 CRUD ----------
_FUNC_CODE_RE = r"^[A-Za-z0-9_]+$"


class FunctionCreate(BaseModel):
    code: str = Field(..., min_length=1, max_length=64, pattern=_FUNC_CODE_RE,
                      description="函数代码（仅英文/数字/下划线，作为文件名）")
    type: str = Field(..., min_length=1, max_length=64,
                      description="函数类型（对应文件夹名）")
    name: str = Field(..., min_length=1, max_length=128)
    description: str = Field("", max_length=2000)
    enabled: bool = Field(True)
    language: str = Field("python", pattern=r"^(python|javascript)$",
                          description="函数语言（决定代码体高亮）")
    inputs: list[ParamItem] = Field(default_factory=list)
    outputs: list[OutputItem] = Field(default_factory=list)
    codeBody: str = Field("", description="代码体（impl 实现函数体）")


class FunctionUpdate(BaseModel):
    type: Optional[str] = Field(None, min_length=1, max_length=64)
    name: Optional[str] = Field(None, min_length=1, max_length=128)
    description: Optional[str] = Field(None, max_length=2000)
    enabled: Optional[bool] = None
    language: Optional[str] = Field(None, pattern=r"^(python|javascript)$")
    inputs: Optional[list[ParamItem]] = None
    outputs: Optional[list[OutputItem]] = None
    codeBody: Optional[str] = None


# ---------- 响应 ----------
class FunctionOut(BaseModel):
    code: str
    type: str
    name: str
    description: str
    enabled: bool
    language: str
    inputs: list[ParamItem]
    outputs: list[OutputItem]
    codeBody: str
    updatedAt: int

    @classmethod
    def from_meta(cls, type_: str, code: str, meta: dict) -> "FunctionOut":
        inputs = [ParamItem(**p) for p in (meta.get("inputs") or [])]
        outputs = [OutputItem(**o) for o in (meta.get("outputs") or [])]
        return cls(
            code=code,
            type=type_,
            name=meta.get("name", code),
            description=meta.get("description", "") or "",
            enabled=bool(meta.get("enabled", True)),
            language=str(meta.get("language", "python")),
            inputs=inputs,
            outputs=outputs,
            codeBody=str(meta.get("code_body", "")),
            updatedAt=int(meta.get("updated_at", 0)),
        )


class TypeItem(BaseModel):
    name: str
    count: int
    isPreset: bool


class TypeCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=64,
                      description="类型名称（英文/数字/下划线/中文，作为文件夹名）")


class TypeRename(BaseModel):
    name: str = Field(..., min_length=1, max_length=64,
                      description="新名称")
