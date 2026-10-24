"""automation_plan 子执行器：调起 huace-test-runner + 实时日志 + 执行记录

约定：
<project.workspace_path>/AI-自动化测试记录/<plan-id>/<run-id>/
  ├── meta.yaml            # 整体运行元信息（启动时立即写，结束时覆写）
  ├── output.log           # 原始 stdout+stderr 全文
  └── flows/
        └── <flow-id>.yaml # 每个编排的执行状态（结束统一写）

run-id 格式：YYYYMMDD-HHMMSS-mmm（如 20261014-201503-042）

per-flow 状态解析（基于 huace-test-runner 6.0+ ProgressLogger 固定输出格式）：
- "→ HH:MM:SS.mmm Flow N/M · ..."      → 该 flow 开始
- "✓ HH:MM:SS.mmm Flow N/M · ..."      → 该 flow 通过
- "✗ HH:MM:SS.mmm Flow N/M · ..."      → 该 flow 失败
- 进程退出 0 + 无失败 → 剩余 flow 标 passed
- 进程退出非 0 → 剩余 flow 标 failed（runner 默认 fail-fast）

meta.yaml 生命周期：
- start_run  → status=running（写盘），这样 list/get 立即可见
- 结束（成功/失败/取消） → _wait_and_finalize 覆写同一份 meta.yaml
"""
from __future__ import annotations

import asyncio
import os
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml

from app.core.exceptions import BizException, NotFound
from app.modules.automation_plan import _paths as plan_paths


# ============================================================
# 常量
# ============================================================
RUNS_DIR = "AI-自动化测试记录"
META_FILE = "meta.yaml"
OUTPUT_LOG = "output.log"
FLOWS_DIR = "flows"

# huace-test-runner ProgressLogger 输出的 ANSI 颜色码
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

# 解析匹配：箭头 + 时间戳 + "Flow N/M"
_FLOW_LINE_RE = re.compile(r"(→|✓|✗).*Flow\s+(\d+)\s*/\s*(\d+)")


# ============================================================
# 路径工具
# ============================================================

def runs_root(workspace_path: str) -> Path:
    p = Path(workspace_path) / RUNS_DIR
    p.mkdir(parents=True, exist_ok=True)
    return p


def plan_runs_dir(workspace_path: str, plan_id: str) -> Path:
    p = runs_root(workspace_path) / plan_id
    p.mkdir(parents=True, exist_ok=True)
    return p


def run_dir(workspace_path: str, plan_id: str, run_id: str) -> Path:
    p = plan_runs_dir(workspace_path, plan_id) / run_id
    p.mkdir(parents=True, exist_ok=True)
    return p


def new_run_id() -> str:
    """YYYYMMDD-HHMMSS-mmm"""
    t = time.localtime()
    return time.strftime("%Y%m%d-%H%M%S", t) + f"-{int((t.tm_sec * 1000) % 1000):03d}"


# ============================================================
# 内存中的执行器注册表
# ============================================================
@dataclass
class RunningProcess:
    process: subprocess.Popen
    run_id: str
    plan_id: str
    workspace_path: str
    project_dir: str
    skills_dir: str
    system_prompt: str
    command: list
    status: str = "running"           # running | completed | failed
    exit_code: Optional[int] = None
    started_at: int = 0
    ended_at: Optional[int] = None
    error: Optional[str] = None
    log_offset: int = 0              # SSE 客户端上次读到的字节位置


_RUNNING: dict[str, RunningProcess] = {}
_LOCK = threading.Lock()


def _now_ms() -> int:
    return int(time.time() * 1000)


# ============================================================
# 公开：启动一次执行
# ============================================================
def start_run(
    workspace_path: str,
    plan_id: str,
    skills_dir: str,
    system_prompt: str,
) -> dict:
    """启动 huace-test-runner 子进程（异步）

    返回 {"runId", "status", "startedAt", "command"}
    """
    # 校验计划存在
    plan_dir = plan_paths.find_dir_by_id(workspace_path, plan_id)
    if plan_dir is None:
        raise NotFound(f"计划不存在：{plan_id}")

    # 同计划已有运行中 → 拒绝
    with _LOCK:
        for rp in _RUNNING.values():
            if rp.plan_id == plan_id and rp.status == "running":
                raise BizException(f"该计划已有运行中的执行（run-id={rp.run_id}），请先等待或取消")

    run_id = new_run_id()
    rd = run_dir(workspace_path, plan_id, run_id)
    log_p = rd / OUTPUT_LOG

    cmd = [
        "huace-test-runner", "test",
        "--project-dir", workspace_path,
        "--plan-id", plan_id,
        "--skills-dir", skills_dir,
        "--system-prompt", system_prompt,
    ]

    # 读 plan 自身的 notification 配置，给通知占位填上更有意义的内容
    notif_channels, notif_recipients = _read_plan_notification(workspace_path, plan_id)
    print(
        f"[run] 将通知 plan={plan_id} "
        f"channels={list(notif_channels)} "
        f"recipients={notif_recipients!r}",
        flush=True,
    )

    # 启动子进程
    log_fp = log_p.open("w", encoding="utf-8", newline="")
    try:
        process = subprocess.Popen(
            cmd,
            stdout=log_fp,
            stderr=subprocess.STDOUT,
            cwd=workspace_path,
            env={
                **os.environ,
                "PYTHONIOENCODING": "utf-8",
                "PYTHONUTF8": "1",
                "NO_COLOR": "1",       # 关掉 ANSI 颜色，便于回显
            },
        )
    except OSError as e:
        log_fp.close()
        raise BizException(f"无法启动执行器：{e}") from e

    started_at = _now_ms()
    rp = RunningProcess(
        process=process,
        run_id=run_id,
        plan_id=plan_id,
        workspace_path=workspace_path,
        project_dir=workspace_path,
        skills_dir=skills_dir,
        system_prompt=system_prompt,
        command=cmd,
        started_at=started_at,
    )
    with _LOCK:
        _RUNNING[run_id] = rp

    # 立刻把 meta.yaml 写出来（status=running），这样 list_runs / get_run_detail
    # 在执行过程中也能看到这条记录。
    try:
        _write_meta(
            rd,
            {
                "runId": run_id,
                "planId": plan_id,
                "startedAt": started_at,
                "endedAt": None,
                "durationMs": None,
                "status": "running",
                "exitCode": None,
                "command": " ".join(cmd),
                "skillsDir": skills_dir,
                "systemPrompt": system_prompt,
                "flowCount": 0,
                "passedFlowCount": 0,
                "failedFlowCount": 0,
                "error": None,
                "notification": {
                    "channels": sorted(list(notif_channels)),
                    "recipients": notif_recipients,
                },
            },
        )
    except OSError:
        # meta.yaml 写不进不阻塞启动；只是这条 run 在 list_runs 里可能暂时看不到
        pass

    # 后台线程等结束
    threading.Thread(
        target=_wait_and_finalize,
        args=(workspace_path, plan_id, run_id),
        daemon=True,
    ).start()

    return {
        "runId": run_id,
        "status": "running",
        "startedAt": started_at,
        "command": " ".join(cmd),
    }


# ============================================================
# 后台：等待结束 + 覆写 meta + 写 flow yaml
# ============================================================
def _wait_and_finalize(workspace_path: str, plan_id: str, run_id: str):
    with _LOCK:
        rp = _RUNNING.get(run_id)
    if rp is None:
        return
    try:
        exit_code = rp.process.wait(timeout=3600)  # 1 小时
    except subprocess.TimeoutExpired:
        try:
            rp.process.kill()
        except OSError:
            pass
        exit_code = -1
        rp.error = "执行超时（>1 小时），已强制终止"
    except Exception as e:
        exit_code = -2
        rp.error = f"等待进程异常：{e}"

    rp.exit_code = exit_code
    # 取消由 cancel_run 标记 status="cancelled"，这里尊重它
    if rp.status != "cancelled":
        rp.status = "completed" if exit_code == 0 else "failed"
    rp.ended_at = _now_ms()

    # 解析 per-flow
    flows = _parse_flow_status(workspace_path, plan_id, run_id, rp.status)

    # 覆写 meta.yaml（保留启动时写入的 notification 字段；其余按最终态更新）
    rd = run_dir(workspace_path, plan_id, run_id)
    notif_channels, notif_recipients = _read_plan_notification(workspace_path, plan_id)
    meta = {
        "runId": run_id,
        "planId": plan_id,
        "startedAt": rp.started_at,
        "endedAt": rp.ended_at,
        "durationMs": rp.ended_at - rp.started_at,
        "status": rp.status,
        "exitCode": exit_code,
        "command": " ".join(rp.command),
        "skillsDir": rp.skills_dir,
        "systemPrompt": rp.system_prompt,
        "flowCount": len(flows),
        "passedFlowCount": sum(1 for f in flows if f.get("status") == "passed"),
        "failedFlowCount": sum(1 for f in flows if f.get("status") == "failed"),
        "error": rp.error,
        "notification": {
            "channels": sorted(list(notif_channels)),
            "recipients": notif_recipients,
        },
    }
    try:
        _write_meta(rd, meta)
    except OSError as e:
        print(f"[run] meta.yaml write failed: {e}", flush=True)

    # 写 flows/*.yaml
    flows_root = rd / FLOWS_DIR
    flows_root.mkdir(exist_ok=True)
    for fl in flows:
        # 文件名用 flow_id（如果有），否则用 index
        flow_key = fl.get("flowId") or f"flow-{fl.get('index', 0)}"
        # 替换 Windows 非法字符
        safe_key = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", flow_key)
        fp = flows_root / f"{safe_key}.yaml"
        with fp.open("w", encoding="utf-8") as fh:
            yaml.safe_dump(fl, fh, allow_unicode=True, sort_keys=False)


def _write_meta(rd: Path, data: dict) -> None:
    """原子写一份 meta.yaml（start_run / _wait_and_finalize 共用）"""
    p = rd / META_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)
    tmp.replace(p)


def _read_plan_notification(workspace_path: str, plan_id: str) -> tuple[set[str], str]:
    """读 plan meta.yaml 里的 notification 字段，返回 (channels set, recipients str)"""
    try:
        plan_dir = plan_paths.find_dir_by_id(workspace_path, plan_id)
        if plan_dir is None:
            return set(), ""
        meta = (plan_dir / plan_paths.META_FILE).read_text(encoding="utf-8")
        body = yaml.safe_load(meta) or {}
        if not isinstance(body, dict):
            return set(), ""
        notif = body.get("notification") or {}
        chans = set(str(c) for c in (notif.get("channels") or []) if c)
        recips = str(notif.get("recipients") or "")
        return chans, recips
    except (OSError, yaml.YAMLError):
        return set(), ""


# ============================================================
# Per-flow 状态解析（基于 ProgressLogger 输出格式）
# ============================================================
def _parse_flow_status(
    workspace_path: str,
    plan_id: str,
    run_id: str,
    final_status: str,
) -> list[dict]:
    rd = run_dir(workspace_path, plan_id, run_id)
    log_p = rd / OUTPUT_LOG
    if not log_p.is_file():
        return []

    text = log_p.read_text(encoding="utf-8", errors="replace")
    flows: dict[int, dict] = {}  # index -> flow dict
    log_rel = OUTPUT_LOG  # 相对记录目录

    for raw_line in text.splitlines():
        clean = _ANSI_RE.sub("", raw_line)
        m = _FLOW_LINE_RE.search(clean)
        if not m:
            continue
        arrow, idx_s, total_s = m.group(1), m.group(2), m.group(3)
        try:
            idx = int(idx_s)
            total = int(total_s)
        except ValueError:
            continue
        fl = flows.setdefault(idx, {
            "index": idx,
            "flowId": None,
            "total": total,
            "status": "running",
            "startedAt": None,
            "endedAt": None,
            "error": None,
            "logFile": log_rel,
        })
        if arrow == "→":
            fl["status"] = "running"
        elif arrow == "✓":
            fl["status"] = "passed"
            fl["endedAt"] = _now_ms()
        elif arrow == "✗":
            fl["status"] = "failed"
            fl["endedAt"] = _now_ms()
            # 错误信息：取 arrow 后的 "— X ─ Y" 形式
            err_part = clean.split("—", 1)[-1].strip() if "—" in clean else clean
            fl["error"] = err_part

    out = []
    for idx in sorted(flows.keys()):
        fl = flows[idx]
        if fl["status"] == "running":
            # 进程已结束但仍有 flow 没收到 done/fail 信号 → 推断
            fl["status"] = "failed" if final_status == "failed" else "skipped"
        out.append(fl)
    return out


# ============================================================
# 列表 / 详情 / 日志文件
# ============================================================
def list_runs(workspace_path: str, plan_id: str) -> list[dict]:
    pdir = plan_runs_dir(workspace_path, plan_id)
    out: list[dict] = []
    for d in pdir.iterdir():
        if not d.is_dir():
            continue
        meta_p = d / META_FILE
        if not meta_p.is_file():
            continue
        try:
            with meta_p.open("r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
        except (OSError, yaml.YAMLError):
            continue
        if not isinstance(data, dict):
            continue
        out.append({
            "runId": d.name,
            "planId": data.get("planId") or plan_id,
            "startedAt": int(data.get("startedAt") or 0),
            "endedAt": data.get("endedAt"),
            "durationMs": data.get("durationMs"),
            "status": data.get("status") or "unknown",
            "flowCount": int(data.get("flowCount") or 0),
            "passedFlowCount": int(data.get("passedFlowCount") or 0),
            "failedFlowCount": int(data.get("failedFlowCount") or 0),
            "exitCode": data.get("exitCode"),
            "command": data.get("command"),
            "error": data.get("error"),
        })
    out.sort(key=lambda x: x.get("startedAt") or 0, reverse=True)
    return out


def get_run_detail(workspace_path: str, plan_id: str, run_id: str) -> dict:
    d = run_dir(workspace_path, plan_id, run_id)
    meta_p = d / META_FILE
    if not meta_p.is_file():
        raise NotFound(f"执行记录不存在：{run_id}")
    with meta_p.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}

    flows = []
    fd_root = d / FLOWS_DIR
    if fd_root.is_dir():
        for fp in sorted(fd_root.iterdir()):
            if fp.suffix != ".yaml":
                continue
            try:
                with fp.open("r", encoding="utf-8") as f:
                    fd = yaml.safe_load(f) or {}
                if isinstance(fd, dict):
                    flows.append(fd)
            except (OSError, yaml.YAMLError):
                continue

    return {
        **data,
        "runId": run_id,
        "flows": flows,
    }


def get_run_log_text(workspace_path: str, plan_id: str, run_id: str) -> str:
    d = run_dir(workspace_path, plan_id, run_id)
    log_p = d / OUTPUT_LOG
    if not log_p.is_file():
        return ""
    return log_p.read_text(encoding="utf-8", errors="replace")


# ============================================================
# 状态查询（实时）
# ============================================================
def get_run_status(workspace_path: str, plan_id: str, run_id: str) -> dict:
    """返回当前运行状态（live 或已完成）"""
    with _LOCK:
        rp = _RUNNING.get(run_id)
    if rp is not None:
        # 实时：读 log file 当前大小
        log_p = run_dir(workspace_path, plan_id, run_id) / OUTPUT_LOG
        size = log_p.stat().st_size if log_p.is_file() else 0
        return {
            "runId": run_id,
            "planId": plan_id,
            "status": rp.status,
            "exitCode": rp.exit_code,
            "startedAt": rp.started_at,
            "endedAt": rp.ended_at,
            "logBytes": size,
            "error": rp.error,
        }
    # 已完成：从 disk 读
    meta_p = run_dir(workspace_path, plan_id, run_id) / META_FILE
    if not meta_p.is_file():
        raise NotFound(f"执行记录不存在：{run_id}")
    with meta_p.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return {
        "runId": run_id,
        "planId": plan_id,
        "status": data.get("status") or "unknown",
        "exitCode": data.get("exitCode"),
        "startedAt": data.get("startedAt"),
        "endedAt": data.get("endedAt"),
        "logBytes": (run_dir(workspace_path, plan_id, run_id) / OUTPUT_LOG).stat().st_size
            if (run_dir(workspace_path, plan_id, run_id) / OUTPUT_LOG).is_file() else 0,
        "error": data.get("error"),
    }


# ============================================================
# SSE：实时日志流
# ============================================================
async def stream_run_logs(
    workspace_path: str,
    plan_id: str,
    run_id: str,
    poll_interval: float = 0.5,
    idle_timeout: float = 30.0,
):
    """SSE Generator：每次返回新增的日志行

    客户端通过 `?from=N` 指定起始字节偏移（默认 0）
    进程结束后最多 idle_timeout 秒内仍允许读残留日志，然后发 [DONE] 终止
    """
    from fastapi.responses import StreamingResponse

    log_p = run_dir(workspace_path, plan_id, run_id) / OUTPUT_LOG
    if not log_p.exists():
        # 可能进程启动失败
        async def _empty():
            yield "data: [ERROR] 日志文件不存在\n\n"
            yield "data: [DONE]\n\n"
        return StreamingResponse(_empty(), media_type="text/event-stream")

    async def _gen():
        offset = 0
        last_change = time.time()
        while True:
            try:
                size = log_p.stat().st_size
            except OSError:
                size = 0
            if size > offset:
                with log_p.open("r", encoding="utf-8", errors="replace") as f:
                    f.seek(offset)
                    chunk = f.read(size - offset)
                offset = size
                # ANSI 清洗（NO_COLOR 已设，基本无 ANSI；保险起见再过一遍）
                chunk = _ANSI_RE.sub("", chunk)
                if chunk:
                    # SSE 协议：多行 chunk 必须每行单独带 "data: " 前缀，
                    # 否则中间行会被浏览器当 comment 丢弃，整段日志只剩首行。
                    # 这里把 chunk 内部所有换行都补成 "data: " 前缀，
                    # 这样浏览器解析时会把它们以 \n 拼回去，恢复原文。
                    safe = chunk.replace("\r\n", "\n").replace("\n", "\ndata: ")
                    yield f"data: {safe}\n\n"
                last_change = time.time()
            # 进程是否结束
            with _LOCK:
                rp = _RUNNING.get(run_id)
            alive = rp is not None and rp.status == "running"
            if not alive:
                if time.time() - last_change > idle_timeout:
                    yield "data: [DONE]\n\n"
                    return
            await asyncio.sleep(poll_interval)

    return StreamingResponse(_gen(), media_type="text/event-stream")


def cancel_run(workspace_path: str, plan_id: str, run_id: str) -> dict:
    """强制终止运行中的进程（已完成的不处理）"""
    with _LOCK:
        rp = _RUNNING.get(run_id)
    if rp is None or rp.status != "running":
        raise BizException(f"该执行不在运行中：{run_id}")
    try:
        rp.process.kill()
    except OSError as e:
        raise BizException(f"无法终止进程：{e}") from e
    rp.status = "cancelled"
    rp.error = "用户取消"
    return {"runId": run_id, "status": "cancelled"}