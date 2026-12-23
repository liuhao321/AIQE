"""automation_flow 模块的请求 / 响应模型"""
from typing import Optional

from pydantic import BaseModel, Field


class AutomationFlowCreateIn(BaseModel):
    """新建编排"""
    name: str = Field(..., min_length=1, max_length=200, description="编排名称（对应 YAML 顶层 name）")
    description: str = Field(default="", max_length=1000, description="说明（V1 新增字段）")


class AutomationFlowUpdateIn(BaseModel):
    """保存编排（编辑视图用）

    - name: 必填
    - description: 选填
    - case_flows: 节点列表（V2 编辑节点时填充；V1 始终为 []）
    """
    name: str = Field(..., min_length=1, max_length=200, description="编排名称")
    description: str = Field(default="", max_length=1000, description="说明")
    case_flows: list[dict] = Field(default_factory=list, description="节点列表")


class AutomationFlowSummary(BaseModel):
    """列表页用的摘要（id / name / description / nodeCount / updatedAt）"""
    id: str
    name: str
    description: str = ""
    nodeCount: int = 0
    updatedAt: int = 0


class AutomationFlowDetail(BaseModel):
    """详情：返回 YAML 完整 body + 计算字段"""
    id: str
    name: str
    priority: str = "medium"
    tags: list[str] = Field(default_factory=list)
    description: str = ""
    case_flows: list[dict] = Field(default_factory=list)
    nodeCount: int = 0
    updatedAt: int = 0
