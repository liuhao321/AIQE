"""automation_plan 模块的请求 / 响应模型"""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


# ============================================================
# 请求模型
# ============================================================

class AutomationPlanCreateIn(BaseModel):
    """新建计划，可指定当前环境。"""
    environmentKey: Optional[str] = Field(default=None, max_length=128)
    name: str = Field(..., min_length=1, max_length=200, description="计划名称")
    description: str = Field(default="", max_length=1000, description="说明")


class AutomationPlanUpdateIn(BaseModel):
    """保存计划（编辑视图）

    字段命名与 Phase1 参考格式对齐：
    - environmentKey（不是 environment）
    - executionStrategy（不是 strategy.mode；扁平字符串）
    - flows[].sourceFlowId + sourceFlowFile + name + priority + tags
    - 保留 description / notification（V1 占位 UI 字段）
    """
    name: str = Field(..., min_length=1, max_length=200, description="计划名称")
    description: str = Field(default="", max_length=1000, description="说明")
    priority: str = Field(default="medium", pattern=r"^(high|medium|low)$", description="计划优先级")
    environmentKey: Optional[str] = Field(default=None, max_length=128, description="执行环境 key")
    executionStrategy: str = Field(default="serial", pattern=r"^(serial|parallel)$", description="执行策略")
    flows: list[dict] = Field(
        default_factory=list,
        description="选中的编排列表 [{sourceFlowId, sourceFlowFile, name, priority, tags}, ...]",
    )
    notification: Optional[dict] = Field(default=None, description="通知配置 V2 占位")


class AutomationRunStartIn(BaseModel):
    """启动一次执行（前端立即执行确认弹窗提交的 body）"""
    skillsDir: str = Field(..., min_length=1, max_length=1000, description="skills 目录路径")
    systemPrompt: str = Field(..., min_length=1, max_length=8000, description="追加到 Agent 的系统提示词")


# ============================================================
# 响应模型
# ============================================================

class AutomationPlanSummary(BaseModel):
    """列表页摘要（与 Phase1 参考字段对齐）"""
    id: str                           # == 目录名
    name: str
    description: str = ""
    priority: str = "medium"
    flowCount: int = 0
    environmentKey: Optional[str] = None
    updatedAt: int = 0


class AutomationPlanDetail(BaseModel):
    """详情：返回 YAML 完整 body + 派生字段"""
    id: str
    name: str
    description: str = ""
    priority: str = "medium"
    flows: list[Any] = Field(default_factory=list)
    environmentKey: Optional[Any] = None
    executionStrategy: str = "serial"
    notification: Optional[Any] = None
    flowCount: int = 0
    created_at: str = ""
    updatedAt: int = 0
