"""录制业务逻辑：单例守卫、批次目录、状态快照

只做三件事：
1. 保证**同时只有一个录制**（CLI 把 mitmweb 的 pid 写在全局文件里，两个会打架）
2. 保证输出目录落在项目工作空间内（`FunctionTool` 不走 `ProjectBackend`）
3. 把子进程的状态整理成给前端 / 给模型看的快照
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
from pathlib import Path

from app.common import tool_cli
from app.config import settings
from app.core.exceptions import BizException
from app.modules.record_center import recorder

logger = logging.getLogger("app.record_center")

# 同时只允许一个录制：CLI 的 pid 文件是全局的（~/.<抓包录制CLI名>.pid）
_lock = threading.Lock()
_current: recorder.Recording | None = None

# 技能自带的检测脚本（相对项目工作空间）
_INSPECT_SCRIPT = Path(".aiqe") / "skills" / tool_cli.mitmproxy_record_skill() / "scripts" / "inspect_recording.py"


def enabled() -> bool:
    """抓包录制功能开没开"""
    return bool(settings.AI_RECORD_ENABLED)


def resolve_output_dir(workspace_path: str, output_dir: str = "") -> Path:
    """把输出目录解析成绝对路径，并确保落在项目工作空间内

    `output_dir` 留空 = `<工作空间>/<AI_RECORD_OUTPUT_DIRNAME>`。
    """
    if not workspace_path:
        raise BizException("没有项目工作空间，无法确定录制输出目录")
    root = Path(workspace_path).resolve()
    name = (output_dir or "").strip() or settings.AI_RECORD_OUTPUT_DIRNAME
    target = Path(name)
    if not target.is_absolute():
        target = root / target
    target = Path(os.path.normpath(str(target)))
    try:
        target.relative_to(root)
    except ValueError:
        raise BizException(
            f"输出目录超出项目工作空间范围，已拒绝：{name}",
        ) from None
    return target


def _snapshot(rec: recorder.Recording) -> dict:
    """把一次录制整理成快照"""
    return {
        "recording": True,
        "batchId": rec.batch_id,
        "batchDir": str(rec.batch_dir),
        "outputRoot": str(rec.output_root),
        "controlUrl": rec.control_url,
        "webUrl": f"http://127.0.0.1:{rec.web_port}/",
        "proxyAddress": rec.proxy_address,
        "startedAt": int(rec.started_at * 1000),
        "rawFiles": recorder.list_raw_files(rec.batch_dir),
    }


def status() -> dict:
    """当前录制状态"""
    rec = _current
    if rec is None:
        return {"recording": False}
    if not rec.running():
        # 子进程已经没了（用户可能在控制面板外面把它停掉了）
        return {
            "recording": False,
            "batchId": rec.batch_id,
            "batchDir": str(rec.batch_dir),
            "rawFiles": recorder.list_raw_files(rec.batch_dir),
        }
    return _snapshot(rec)


def start(
    workspace_path: str,
    *,
    output_dir: str = "",
    resource_filter: str = "off",
    open_browser: bool = True,
) -> dict:
    """启动一次录制

    Returns:
        录制快照（含控制面板地址、代理地址、批次目录）
    """
    global _current

    if not enabled():
        raise BizException(
            "抓包录制功能未开启（请在 backend/.env 里把 AI_RECORD_ENABLED 设为 true）",
        )
    if not recorder.cli_available():
        raise BizException(
            f"未找到 {recorder.cli_name()} 命令，请先安装该工具后再启动录制",
        )
    if not recorder.mitmweb_available():
        raise BizException(
            "未找到 mitmweb，请先安装 mitmproxy（pip install mitmproxy）后再启动录制",
        )
    if resource_filter not in ("off", "static", "api-only"):
        raise BizException(
            f"资源过滤模式只能是 off / static / api-only，收到：{resource_filter}",
        )

    root = resolve_output_dir(workspace_path, output_dir)

    with _lock:
        if _current is not None and _current.running():
            raise BizException(
                "已有录制在进行，请先停止后再启动（控制面板地址："
                f"{_current.control_url}）",
            )

        batch_id = recorder.make_batch_id(root)
        rec = recorder.spawn_record(
            output_root=root,
            batch_id=batch_id,
            proxy_port=settings.AI_RECORD_PROXY_PORT,
            web_port=settings.AI_RECORD_WEB_PORT,
            control_port=settings.AI_RECORD_CONTROL_PORT,
            resource_filter=resource_filter,
            open_browser=open_browser,
        )
        ready, reason = recorder.wait_ready(
            rec, settings.AI_RECORD_STARTUP_TIMEOUT,
        )
        if not ready:
            recorder.terminate(rec)
            tail = recorder.read_log_tail(rec.batch_dir)
            logger.warning("[record_center] 录制启动失败：%s", reason)
            raise BizException(
                f"录制启动失败：{reason}"
                + (f"\n录制日志：\n{tail}" if tail else ""),
            )
        _current = rec
        logger.info(
            "[record_center] 录制已启动: batch=%s dir=%s control=%s",
            rec.batch_id, rec.batch_dir, rec.control_url,
        )
        return _snapshot(rec)


def stop() -> dict:
    """停止当前录制"""
    global _current

    with _lock:
        rec = _current
        if rec is None:
            raise BizException("当前没有正在进行的录制")
        result = recorder.stop_record(rec, settings.AI_RECORD_STOP_TIMEOUT)
        _current = None
        logger.info("[record_center] 录制已停止: batch=%s (%s)", rec.batch_id, result)
        return {
            "message": result,
            "batchId": rec.batch_id,
            "batchDir": str(rec.batch_dir),
            "rawFiles": recorder.list_raw_files(rec.batch_dir),
        }


def inspect(workspace_path: str, batch_dir: str = "") -> str:
    """看录制摘要（不把 raw 文件整个读进上下文）

    走技能自带的 `scripts/inspect_recording.py` —— 一次录制动辄几百 KB ~ 几 MB，
    直接 Read 会把上下文撑爆。
    """
    script = Path(workspace_path) / _INSPECT_SCRIPT
    if not script.is_file():
        raise BizException(
            "工作空间里没有找到录制检测脚本"
            f"（{_INSPECT_SCRIPT.as_posix()}），请确认已上传 {tool_cli.mitmproxy_record_skill()} 技能",
        )
    target = batch_dir.strip()
    if not target:
        rec = _current
        target = str(rec.batch_dir) if rec is not None else ""
    if not target:
        raise BizException("还没有可检测的录制结果")
    try:
        proc = subprocess.run(
            [sys.executable, str(script), target],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise BizException(f"检测录制结果失败：{exc}") from exc
    out = (proc.stdout or b"").decode("utf-8", errors="replace")
    err = (proc.stderr or b"").decode("utf-8", errors="replace")
    # 退出码非 0 也可能有有效输出（没有 raw 文件时脚本返回 1）
    return (out + ("\n" + err if err else "")).strip()
