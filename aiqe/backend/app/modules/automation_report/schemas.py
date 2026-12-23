"""automation_report 模块的响应模型"""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class PlanSummary(BaseModel):
    """测试计划摘要（列表 + 汇总共用）"""
    id: str = Field(..., description="计划 id（= 目录名）")
    name: str = Field(..., description="计划名（来自 environment.properties.plan.name）")
    dirName: str = Field(..., description="原始目录名（用于显示）")
    executionCount: int = Field(default=0, description="执行次数")
    passRate: float = Field(default=0.0, description="全部通过率（0~1）")
    failRate: float = Field(default=0.0, description="失败率（0~1，含 failed+broken）")
    lastExecutionAt: Optional[str] = Field(default=None, description="最近一次执行时间（目录名 YYYYMMDD-HHMMSS）")
    updatedAt: int = Field(default=0, description="目录 mtime（毫秒）")


class ExecutionSummary(BaseModel):
    """单次执行摘要（列表行用）"""
    id: str = Field(..., description="执行 id（= 目录名 YYYYMMDD-HHMMSS）")
    planId: str = Field(..., description="所属计划 id")
    planName: str = Field(default="", description="计划名")
    executionAt: str = Field(..., description="执行时间（YYYY-MM-DD HH:MM:SS）")
    caseCount: int = Field(default=0, description="用例总数（result.json 个数）")
    passedCount: int = Field(default=0, description="通过用例数")
    failedCount: int = Field(default=0, description="失败用例数（failed + broken）")
    durationMs: int = Field(default=0, description="耗时（毫秒）")
    durationText: str = Field(default="0s", description="耗时（可读）")
    status: str = Field(default="unknown", description="本次执行汇总状态（passed/failed/broken/mixed/unknown）")
    artifactObject: str = Field(default="", description="产物对象名（MinIO；未上传为空）")
    downloadUrl: str = Field(default="", description="产物预签名下载链接（有效期有限；未上传为空）")


class PlanDetail(BaseModel):
    """计划详情 = 汇总 + 执行列表"""
    plan: PlanSummary
    executions: list[ExecutionSummary] = Field(default_factory=list)


class ExecutionDetail(BaseModel):
    """执行详情（查看弹窗用）"""
    id: str
    planId: str
    planName: str
    executionAt: str
    caseCount: int = 0
    passedCount: int = 0
    failedCount: int = 0
    durationMs: int = 0
    durationText: str = "0s"
    status: str = "unknown"
    cases: list[dict] = Field(default_factory=list, description="用例明细（name/status/duration/...)")
    artifactObject: str = Field(default="", description="产物对象名（MinIO；未上传为空）")
    downloadUrl: str = Field(default="", description="产物预签名下载链接（有效期有限；未上传为空）")


class CustomReportResponse(BaseModel):
    """自封装 HTML 报告数据（前端嵌入用）"""
    planId: str
    planName: str
    executionId: str
    executionAt: str
    caseCount: int = 0
    passedCount: int = 0
    failedCount: int = 0
    durationMs: int = 0
    durationText: str = "0s"
    status: str = "unknown"
    passRate: float = 0.0
    failRate: float = 0.0
    cases: list[dict] = Field(default_factory=list)
    raw: Optional[dict] = Field(default=None, description="原始环境信息（来自 environment.properties 解析）")
    artifactObject: str = Field(default="", description="产物对象名（MinIO；未上传为空）")
    downloadUrl: str = Field(default="", description="产物预签名下载链接（有效期有限；未上传为空）")
