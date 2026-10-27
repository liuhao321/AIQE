"""mcp_center 模块的 Pydantic schemas（请求 / 响应）"""
from typing import Literal, Optional

from pydantic import BaseModel, Field


class McpCreate(BaseModel):
    """新增 MCP

    两种录入方式（mode）：
    - form：按表单字段填写，由后端组装成标准 MCP 配置
    - json：直接给完整 JSON 文本（后端校验后落盘）
    """

    name: str = Field(..., min_length=1, max_length=100, description="MCP 名称（作为配置文件名）")
    mode: Literal["form", "json"] = Field("form", description="录入方式：form=表单 / json=JSON 文本")
    type: str = Field("command", description="MCP 类型：command / http")
    command: str = Field("", max_length=2000, description="启动命令（command 类型）或地址（http 类型）")
    env: dict[str, str] = Field(default_factory=dict, description="环境变量 / 参数（键值对）")
    description: str = Field("", max_length=500, description="说明（一句话）")
    content: str = Field("", max_length=200000, description="JSON 模式下的完整 JSON 文本")


class McpUpdate(BaseModel):
    """保存（编辑）MCP

    - name：新的 MCP 名称；与原名不同 = 改名（配置文件跟着改名）
    - type / command / params / description：与新增表单一一对应
    """

    name: str = Field(..., min_length=1, max_length=100, description="MCP 名称（改名时传新名）")
    type: str = Field("command", description="MCP 类型：command / http")
    command: str = Field("", max_length=2000, description="启动命令（command 类型）或地址（http 类型）")
    params: dict[str, str] = Field(default_factory=dict, description="环境变量 / 参数（键值对）")
    description: str = Field("", max_length=500, description="说明（一句话）")


class McpOut(BaseModel):
    """MCP 列表项"""

    name: str
    type: str
    description: str
    updatedAt: int
    path: str
    fileName: str

    @classmethod
    def from_dict(cls, d: dict) -> "McpOut":
        return cls(
            name=d["name"],
            type=d.get("type") or "unknown",
            description=d.get("description") or "",
            updatedAt=int(d.get("updatedAt") or 0),
            path=d.get("path") or "",
            fileName=d.get("fileName") or "",
        )


class McpDetailOut(McpOut):
    """MCP 详情（详情页回显用）

    - command：命令类型的 `command` + `args` 拼回一串；http 类型是 `url`
    - params：命令类型是 `env`；http 类型是 `headers`
    - content：格式化后的 JSON 全文（原文预览）
    """

    command: str = ""
    params: dict[str, str] = {}
    content: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> "McpDetailOut":
        base = McpOut.from_dict(d).model_dump()
        return cls(
            **base,
            command=d.get("command") or "",
            params=d.get("params") or {},
            content=d.get("content") or "",
        )


class McpStatsOut(BaseModel):
    """当前项目的 MCP 统计"""

    total: int
    command: int
    http: int
    unknown: int

    @classmethod
    def from_dict(cls, d: dict) -> "McpStatsOut":
        return cls(
            total=int(d.get("total") or 0),
            command=int(d.get("command") or 0),
            http=int(d.get("http") or 0),
            unknown=int(d.get("unknown") or 0),
        )
