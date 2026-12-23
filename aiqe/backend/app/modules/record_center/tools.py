"""给 AgentScope 的录制工具

四个工具，权限**写死 ALLOW** —— 引擎看到 ALLOW 直接放行，
**永远不会触发「等待人工确认」**（平台没有确认 UI，触发就是挂死会话）。

工具自己校验输出目录（`FunctionTool` 不走 `ProjectBackend` 的路径边界）。
"""
from __future__ import annotations

from agentscope.permission import PermissionBehavior, PermissionDecision
from agentscope.tool import FunctionTool

from app.common import tool_cli
from app.core.exceptions import BizException
from app.modules.record_center import service

# 录制工具由平台托管，固定放行
_ALLOW = PermissionDecision(
    behavior=PermissionBehavior.ALLOW,
    message="录制工具由平台托管，自动放行。",
)

_START_SCHEMA = {
    "type": "object",
    "properties": {
        "output_dir": {
            "type": "string",
            "description": (
                "录制文件输出根目录（相对项目工作空间，或工作空间内的绝对路径）。"
                "留空则用默认的 AI-信息采集。"
            ),
        },
        "resource_filter": {
            "type": "string",
            "enum": ["off", "static", "api-only"],
            "description": (
                "资源过滤：off=全收；static=跳过 css/js/图片/字体等静态资源；"
                "api-only=只保留 AJAX 接口（json/xml/form/text）。"
            ),
        },
        "open_browser": {
            "type": "boolean",
            "description": "是否打开引导浏览器（抓网页时建议开着）。",
        },
    },
    "required": [],
}

_INSPECT_SCHEMA = {
    "type": "object",
    "properties": {
        "batch_dir": {
            "type": "string",
            "description": "要检测的录制批次目录；留空则用当前正在进行的录制。",
        },
    },
    "required": [],
}


def _fmt_error(exc: Exception) -> str:
    """把业务异常转成模型能读懂的一句话（让它能改道，而不是整轮失败）"""
    if isinstance(exc, BizException):
        return f"录制操作失败：{exc.message}"
    return f"录制操作失败：{exc}"


def build_tools(workspace_path: str) -> list:
    """构造录制工具

    Args:
        workspace_path: 项目工作空间（录制文件落在这里，输出目录也要在它里面）

    Returns:
        AgentScope 工具列表；功能没开启时返回空列表（不挂给智能体）
    """
    if not service.enabled():
        return []

    def start_http_recording(
        output_dir: str = "",
        resource_filter: str = "off",
        open_browser: bool = True,
    ) -> str:
        """启动一次 HTTP/HTTPS 抓包录制。

        录制会在后台常驻，直到调用 StopHttpRecording 或用户在控制面板点「停止录制」。
        启动后请把控制面板地址告诉用户，让用户去操作被测应用产生流量。

        Args:
            output_dir (str): 录制文件输出根目录，留空用默认的 AI-信息采集。
            resource_filter (str): off / static / api-only。
            open_browser (bool): 是否打开引导浏览器。
        """
        try:
            snap = service.start(
                workspace_path,
                output_dir=output_dir,
                resource_filter=resource_filter,
                open_browser=open_browser,
            )
        except Exception as exc:  # noqa: BLE001 - 失败也要让模型看到原因
            return _fmt_error(exc)
        return (
            "录制已启动。\n"
            f"- 控制面板（含「停止录制」按钮）：{snap['controlUrl']}\n"
            f"- mitmweb Web UI：{snap['webUrl']}\n"
            f"- 代理地址：{snap['proxyAddress']}（被测客户端要指向这里）\n"
            f"- 录制文件目录：{snap['batchDir']}\n"
            "请让用户在控制面板操作被测应用产生流量，录完后点「停止录制」，"
            "或调用 StopHttpRecording。"
        )

    def stop_http_recording() -> str:
        """停止当前正在进行的抓包录制。

        Returns:
            停止结果与录制文件目录
        """
        try:
            result = service.stop()
        except Exception as exc:  # noqa: BLE001 - 失败也要让模型看到原因
            return _fmt_error(exc)
        files = result.get("rawFiles") or []
        return (
            f"{result['message']}\n"
            f"- 录制文件目录：{result['batchDir']}\n"
            f"- 录到的文件数：{len(files)}"
            + (f"（{', '.join(files)}）" if files else "")
        )

    def http_recording_status() -> str:
        """查看当前抓包录制的状态。

        Returns:
            是否在录、控制面板地址、录制文件目录
        """
        try:
            snap = service.status()
        except Exception as exc:  # noqa: BLE001 - 失败也要让模型看到原因
            return _fmt_error(exc)
        if not snap.get("recording"):
            extra = ""
            if snap.get("batchDir"):
                extra = f"（上一次录制的文件目录：{snap['batchDir']}）"
            return f"当前没有正在进行的录制{extra}"
        return (
            "正在录制中。\n"
            f"- 控制面板：{snap['controlUrl']}\n"
            f"- 代理地址：{snap['proxyAddress']}\n"
            f"- 录制文件目录：{snap['batchDir']}\n"
            f"- 已录到的文件：{', '.join(snap.get('rawFiles') or []) or '（还没有）'}"
        )

    def inspect_http_recording(batch_dir: str = "") -> str:
        """查看录制结果的接口摘要（接口数量 + 清单）。

        不要直接 Read 录制出来的 raw*.json —— 一次录制可能几 MB，会把上下文撑爆。
        用这个工具拿摘要即可。

        Args:
            batch_dir (str): 批次目录，留空用当前正在进行的录制。
        """
        try:
            return service.inspect(workspace_path, batch_dir)
        except Exception as exc:  # noqa: BLE001 - 失败也要让模型看到原因
            return _fmt_error(exc)

    return [
        FunctionTool(
            start_http_recording,
            name="StartHttpRecording",
            description=f"启动 HTTP/HTTPS 抓包录制（{tool_cli.mitmproxy_record_cmd()}）",
            input_schema=_START_SCHEMA,
            permission=_ALLOW,
            is_concurrency_safe=False,
        ),
        FunctionTool(
            stop_http_recording,
            name="StopHttpRecording",
            description="停止当前正在进行的抓包录制",
            permission=_ALLOW,
            is_concurrency_safe=False,
        ),
        FunctionTool(
            http_recording_status,
            name="HttpRecordingStatus",
            description="查看当前抓包录制的状态",
            permission=_ALLOW,
            is_read_only=True,
        ),
        FunctionTool(
            inspect_http_recording,
            name="InspectHttpRecording",
            description="查看录制结果的接口摘要（接口数量与清单）",
            input_schema=_INSPECT_SCHEMA,
            permission=_ALLOW,
            is_read_only=True,
        ),
    ]
