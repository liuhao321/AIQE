"""record_center 模块的 Pydantic schemas（请求 / 响应）"""
from pydantic import BaseModel, Field


class RecordStart(BaseModel):
    """启动录制"""

    output_dir: str = Field(
        default="",
        max_length=500,
        description=(
            "录制文件输出根目录（相对项目工作空间，或工作空间内的绝对路径）。"
            "留空 = 默认的 AI-信息采集"
        ),
    )
    resource_filter: str = Field(
        default="off",
        max_length=20,
        description="资源过滤：off / static / api-only",
    )
    open_browser: bool = Field(
        default=True,
        description="是否打开引导浏览器",
    )


class RecordOut(BaseModel):
    """录制状态"""

    recording: bool = Field(..., description="是否正在录制")
    batchId: str = Field("", description="批次号")
    batchDir: str = Field("", description="批次目录（录制文件落在这里）")
    outputRoot: str = Field("", description="输出根目录")
    controlUrl: str = Field("", description="控制面板地址（含「停止录制」按钮）")
    webUrl: str = Field("", description="mitmweb Web UI 地址")
    proxyAddress: str = Field("", description="代理地址（被测客户端指向这里）")
    startedAt: int = Field(0, description="启动时间（毫秒时间戳）")
    rawFiles: list[str] = Field(
        default_factory=list,
        description="已录到的 raw 文件名",
    )
    message: str = Field("", description="补充说明（停止时用）")
