"""manual_testcase_sync 模块请求/响应模型"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


# ===== 入参枚举 =====

SourceType = Literal["apitest", "uitest"]
TargetType = Literal["api", "app", "web", "ui"]


# ===== case 数据（前端 parseApitest / parseUitest 的产物） =====

class CaseTable(BaseModel):
    """整张表格：header + rows（rows 是 [k, v, n?] 三元组）"""
    header: list[str] = Field(default_factory=list)
    rows: list[list[str]] = Field(default_factory=list)


class CaseExpectedItem(BaseModel):
    text: str = ""
    ordered: bool = False


class CasePayload(BaseModel):
    """前端传来的已解析 case 对象"""
    id: str = Field(..., description="用例编号（32 hex）")
    title: str = Field(..., min_length=1)
    info: Optional[CaseTable] = None
    # === apitest 用 ===
    request: Optional[CaseTable] = None
    headers: Optional[CaseTable] = None
    urlParams: Optional[CaseTable] = None
    body: Optional[CaseTable] = None
    # === uitest 用 ===
    steps: list[str] = Field(default_factory=list)
    # === 共有 ===
    expected: list[CaseExpectedItem] = Field(default_factory=list)


class SyncRequest(BaseModel):
    sourceType: SourceType
    moduleName: str = Field(..., min_length=1, max_length=64)
    case: CasePayload


# ===== 响应 =====

class SyncResult(BaseModel):
    target_type: TargetType
    module_name: str
    case_path: str = Field(..., description="相对工作空间根的 yaml 路径")
    index_path: str = Field(..., description="相对工作空间根的 _index.yaml 路径")
    updated: bool = Field(..., description="True=覆盖已存在条目；False=首次新增")