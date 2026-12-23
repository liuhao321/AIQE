"""agent_center 模块的 Pydantic schemas（请求 / 响应）"""
from typing import Optional

from pydantic import BaseModel, Field


class AgentCreate(BaseModel):
    """新增智能体"""

    name: str = Field(..., min_length=1, max_length=100, description="智能体名称")
    description: str = Field("", max_length=500, description="说明（选填）")
    system_prompt: str = Field("", max_length=100000, description="系统提示词（多行，选填）")
    model: str = Field("", max_length=100, description="绑定的模型 id（留空 = 不绑定）")
    skills: list[str] = Field(default_factory=list, max_length=200, description="绑定的 Skill 名称列表")
    mcp: list[str] = Field(default_factory=list, max_length=200, description="绑定的 MCP 名称列表")
    prompts: list[str] = Field(
        default_factory=list,
        max_length=50,
        description="绑定的任务提示词（提示词中心里的名称列表）",
    )


class AgentUpdate(BaseModel):
    """编辑智能体

    传 None = 该字段不改；传空串 / 空列表 = 清空。

    - model：绑定的模型 id（空串 = 解绑）
    - skills / mcp：绑定的 Skill / MCP 名称列表（空列表 = 全部解绑）
    """

    name: Optional[str] = Field(None, max_length=100, description="智能体名称（改了就是改名）")
    description: Optional[str] = Field(None, max_length=500, description="说明")
    system_prompt: Optional[str] = Field(None, max_length=100000, description="系统提示词")
    model: Optional[str] = Field(None, max_length=100, description="绑定的模型 id")
    skills: Optional[list[str]] = Field(None, max_length=200, description="绑定的 Skill 名称列表")
    mcp: Optional[list[str]] = Field(None, max_length=200, description="绑定的 MCP 名称列表")
    prompts: Optional[list[str]] = Field(
        None,
        max_length=50,
        description="绑定的任务提示词（提示词中心里的名称列表）；None=不改，空列表=清空",
    )


class AgentOut(BaseModel):
    """智能体输出（列表项 / 详情）

    - model：绑定的模型 id（DB 列名 model_id）
    - mcp：绑定的 MCP 名称列表（DB 列名 mcp_clients）
    - engineCode / migrationPending：执行引擎相关（与 DB 一一对应）
    """

    id: str
    name: str
    description: str
    systemPrompt: str
    model: str
    modelName: str
    skills: list[str]
    mcp: list[str]
    prompts: list[str]
    workspacePath: str
    projectId: str
    enabled: bool
    engineCode: str
    migrationPending: bool
    createdAt: int
    updatedAt: int

    @classmethod
    def from_dict(cls, d: dict) -> "AgentOut":
        return cls(
            id=d.get("id") or "",
            name=d.get("name") or "",
            description=d.get("description") or "",
            systemPrompt=d.get("system_prompt") or "",
            model=d.get("model") or "",
            modelName=d.get("model_name") or "",
            skills=list(d.get("skills") or []),
            mcp=list(d.get("mcp") or []),
            prompts=list(d.get("prompts") or []),
            workspacePath=d.get("workspace_path") or "",
            projectId=d.get("project_id") or "",
            enabled=bool(d.get("enabled")),
            engineCode=d.get("engine_code") or "",
            migrationPending=bool(d.get("migration_pending")),
            createdAt=int(d.get("created_at") or 0),
            updatedAt=int(d.get("updated_at") or 0),
        )
