"""采集任务的请求 / 响应结构"""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class CollectTaskCreate(BaseModel):
    """新建一个后台采集任务"""

    moduleName: str = Field("", max_length=100, description="模块名（一级目录）")
    urls: list[str] = Field(default_factory=list, description="要采集的页面地址列表")
    baseUrl: str = Field("", max_length=500, description="站点根地址（可留空）")
    agentId: str = Field("", max_length=64, description="发起任务的智能体 id")
    sessionId: str = Field("", max_length=64, description="发起任务的会话 id")


class CollectTaskOut(BaseModel):
    """采集任务输出"""

    id: str
    projectId: str = ""
    status: str = ""
    progress: int = 0
    total: int = 0
    message: str = ""
    moduleName: str = ""
    urls: list[str] = Field(default_factory=list)
    outputDir: str = ""
    result: dict[str, Any] = Field(default_factory=dict)
    createdAt: int = 0
    updatedAt: int = 0
