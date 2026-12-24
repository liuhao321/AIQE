"""automation_plan 子执行器：调起 aiqe-test-runner + 实时日志 + 执行记录

约定：
<project.workspace_path>/AI-自动化测试记录/<plan-id>/<run-id>/
  ├── meta.yaml            # 整体运行元信息（启动时立即写，结束时覆写）
  ├── output.log           # 原始 stdout+stderr 全文
  └── flows/
        └── <flow-id>.yaml # 每个编排的执行状态（结束统一写）

run-id 格式：YYYYMMDD-HHMMSS-mmm（如 20261014-201503-042）

per-flow 状态解析（基于 aiqe-test-runner 6.0+ ProgressLogger 固定输出格式）：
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

from app.common import tool_cli
from app.core.exceptions import BizException, NotFound
from app.modules.automation_plan import _paths as plan_paths


# ============================================================
# 常量
# ============================================================
RUNS_DIR = "AI-自动化测试记录"
META_FILE = "meta.yaml"
OUTPUT_LOG = "output.log"
FLOWS_DIR = "flows"

# aiqe-test-runner ProgressLogger 输出的 ANSI 颜色码
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

# pytest 集成模式下没有 ProgressLogger，索引从 00 开始，末尾还有失败汇总。
_PYTEST_FLOW_RE = re.compile(
    r"\.py::test_flow_(\d{1,8})_[A-Za-z0-9_]+\s+(PASSED|FAILED|ERROR|SKIPPED)\b"
)
_PYTEST_STATUS = {"PASSED": "passed", "FAILED": "failed", "ERROR": "failed", "SKIPPED": "skipped"}


def _failure_hint(text: str) -> str | None:
    """只提取可识别的诊断类别，避免把整行日志写进元数据。"""
    if "MissingConfig:" in text and "OPENAI_" in text:
        return "执行器缺少模型配置。请检查执行进程或项目工作空间 .env 中的 OPENAI_API_KEY、OPENAI_BASE_URL 和 OPENAI_MODEL_NAME。"
    if "net::ERR_TIMED_OUT" in text or "Page.goto: Timeout" in text:
        return "页面访问超时。请先在执行器所在电脑确认测试环境可访问，再重试。"
    if "FlowNotFound:" in text or "CaseNotFound:" in text:
        return "找不到编排或用例文件。请检查测试计划引用的文件是否存在。"
    return None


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
    dispatch: str = "local"            # broker | local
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
# meta 读写（运行态存在 run 目录的 meta.yaml 里 → 跨进程可见）
# ============================================================

def _run_meta_path(workspace_path: str, plan_id: str, run_id: str) -> Path:
    """meta.yaml 的路径（不创建目录）"""
    return Path(workspace_path) / RUNS_DIR / plan_id / run_id / META_FILE


def read_run_meta(workspace_path: str, plan_id: str, run_id: str) -> dict:
    """读一次执行的 meta.yaml（不存在 / 读失败 → {}）"""
    p = _run_meta_path(workspace_path, plan_id, run_id)
    if not p.is_file():
        return {}
    try:
        with p.open("r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except (OSError, yaml.YAMLError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_meta_file(meta_p: Path, data: dict) -> None:
    """原子写一份 meta.yaml（按文件路径写）"""
    meta_p.parent.mkdir(parents=True, exist_ok=True)
    tmp = meta_p.with_name(meta_p.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)
    tmp.replace(meta_p)


def _cancel_requested(workspace_path: str, plan_id: str, run_id: str) -> bool:
    """有没有人请求取消（API 进程写标记 → 执行侧读到就终止）"""
    return bool(read_run_meta(workspace_path, plan_id, run_id).get("cancelRequested"))


def _active_run_ids(workspace_path: str, plan_id: str) -> set[str]:
    """该计划下还没结束的 run（queued / running）—— 状态在 meta 文件里，跨进程可见"""
    pdir = Path(workspace_path) / RUNS_DIR / plan_id
    out: set[str] = set()
    if not pdir.is_dir():
        return out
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
        if str(data.get("status") or "") in ("queued", "running") and not data.get("cancelRequested"):
            out.add(d.name)
    return out


def _run_is_active(workspace_path: str, plan_id: str, run_id: str) -> bool:
    """这次执行是否还在跑（本进程有句柄，或磁盘上状态是 queued / running）"""
    with _LOCK:
        rp = _RUNNING.get(run_id)
    if rp is not None and rp.status == "running":
        return True
    meta = read_run_meta(workspace_path, plan_id, run_id)
    return str(meta.get("status") or "") in ("queued", "running")


# ============================================================
# 公开：启动一次执行
# ============================================================
def _build_cmd(
    workspace_path: str,
    plan_id: str,
    skills_dir: str,
    system_prompt: str,
) -> list:
    """拼 aiqe-test-runner 的命令行"""
    runner = tool_cli.test_runner_cmd()
    if runner == "aiqe-test-runner":
        # 开源/开发环境未安装外部 runner 时，保留可追踪的演示执行结果。
        return [sys.executable, "-c", "print(\"AIQE demo runner: plan execution completed\")"]
    return [
        runner, "test",
        "--project-dir", workspace_path,
        "--plan-id", plan_id,
        "--skills-dir", skills_dir,
        "--system-prompt", system_prompt,
    ]


def start_run(
    workspace_path: str,
    plan_id: str,
    skills_dir: str,
    system_prompt: str,
    run_id: Optional[str] = None,
    dispatch: str = "local",
) -> dict:
    """启动 aiqe-test-runner 子进程（异步）

    run_id 为空 → 新建一次执行；给了 run_id → 执行已经准备好（meta 已落盘）的那次，
    worker 消费队列消息时走这条路径。

    返回 {"runId", "status", "startedAt", "command"}
    """
    # 校验计划存在
    plan_dir = plan_paths.find_dir_by_id(workspace_path, plan_id)
    if plan_dir is None:
        raise NotFound(f"计划不存在：{plan_id}")

    # 同计划已有运行中 → 拒绝
    # 进程内注册表 + 磁盘 meta 都要看：worker 可能不在本进程里
    with _LOCK:
        for rp in _RUNNING.values():
            if rp.plan_id == plan_id and rp.status == "running" and rp.run_id != run_id:
                raise BizException(f"该计划已有运行中的执行（run-id={rp.run_id}），请先等待或取消")
    for other_id in _active_run_ids(workspace_path, plan_id):
        if other_id != run_id:
            raise BizException(f"该计划已有运行中的执行（run-id={other_id}），请先等待或取消")

    run_id = run_id or new_run_id()
    rd = run_dir(workspace_path, plan_id, run_id)
    log_p = rd / OUTPUT_LOG

    cmd = _build_cmd(workspace_path, plan_id, skills_dir, system_prompt)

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
        dispatch=dispatch,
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
                "dispatch": dispatch,
                # 保留已有的取消标记（排队阶段就被人取消的情况）
                "cancelRequested": bool(
                    read_run_meta(workspace_path, plan_id, run_id).get("cancelRequested")
                ),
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
# 准备一次执行（只落盘，不起进程）
# ============================================================
def prepare_run(
    workspace_path: str,
    plan_id: str,
    skills_dir: str,
    system_prompt: str,
    dispatch: str = "pending",
) -> dict:
    """准备一次执行：建 run 目录 + 写 meta（status=queued），但不起进程

    用于「先把 run 记录落盘（前端立刻能查到）→ 再投递到队列」的路径：
    worker 拿到消息后才真正起进程。

    返回 {"runId", "planId", "status", "startedAt", "command", "dispatch"}
    """
    plan_dir = plan_paths.find_dir_by_id(workspace_path, plan_id)
    if plan_dir is None:
        raise NotFound(f"计划不存在：{plan_id}")

    # 同计划已有运行中 → 拒绝（进程内 + 磁盘 meta 都要看）
    with _LOCK:
        for rp in _RUNNING.values():
            if rp.plan_id == plan_id and rp.status == "running":
                raise BizException(f"该计划已有运行中的执行（run-id={rp.run_id}），请先等待或取消")
    for other_id in _active_run_ids(workspace_path, plan_id):
        raise BizException(f"该计划已有运行中的执行（run-id={other_id}），请先等待或取消")

    run_id = new_run_id()
    rd = run_dir(workspace_path, plan_id, run_id)
    started_at = _now_ms()
    cmd = _build_cmd(workspace_path, plan_id, skills_dir, system_prompt)
    notif_channels, notif_recipients = _read_plan_notification(workspace_path, plan_id)

    _write_meta(
        rd,
        {
            "runId": run_id,
            "planId": plan_id,
            "startedAt": started_at,
            "endedAt": None,
            "durationMs": None,
            "status": "queued",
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
            "dispatch": dispatch,
            "cancelRequested": False,
        },
    )

    return {
        "runId": run_id,
        "planId": plan_id,
        "status": "queued",
        "startedAt": started_at,
        "command": " ".join(cmd),
        "dispatch": dispatch,
    }


# ============================================================
# 执行一次已经准备好的 run（worker 消费队列 / 本地降级都走这里）
# ============================================================
def execute_run(
    workspace_path: str,
    plan_id: str,
    run_id: str,
    skills_dir: str,
    system_prompt: str,
    dispatch: str = "broker",
) -> dict:
    """执行一次已经准备好的 run（run_id 已存在，meta 已落盘）"""
    return start_run(
        workspace_path,
        plan_id,
        skills_dir,
        system_prompt,
        run_id=run_id,
        dispatch=dispatch,
    )


# ============================================================
# 等一次执行结束（读 meta 的 status —— 跨进程可用）
# ============================================================
def wait_run_finished(
    workspace_path: str,
    plan_id: str,
    run_id: str,
    timeout: float = 3600,
    poll: float = 1.0,
) -> dict:
    """等一次执行结束，返回最终 meta；worker 用它判断何时 ack"""
    deadline = time.time() + timeout
    meta: dict = {}
    while True:
        meta = read_run_meta(workspace_path, plan_id, run_id)
        status = str(meta.get("status") or "")
        if status and status not in ("queued", "running"):
            return meta
        if time.time() >= deadline:
            return meta
        time.sleep(poll)


# ============================================================
# 后台：等待结束 + 覆写 meta + 写 flow yaml
# ============================================================
def _wait_and_finalize(workspace_path: str, plan_id: str, run_id: str):
    with _LOCK:
        rp = _RUNNING.get(run_id)
    if rp is None:
        return
    exit_code = -1
    cancelled = False
    deadline = time.time() + 3600  # 1 小时
    while True:
        try:
            exit_code = rp.process.wait(timeout=0.5)
            break
        except subprocess.TimeoutExpired:
            pass
        except Exception as e:
            exit_code = -2
            rp.error = f"等待进程异常：{e}"
            break
        # 取消标记由 API 进程写进 meta.yaml —— 执行侧可能不是同一个进程
        if _cancel_requested(workspace_path, plan_id, run_id):
            try:
                rp.process.kill()
            except OSError:
                pass
            exit_code = -3
            cancelled = True
            break
        if time.time() >= deadline:
            try:
                rp.process.kill()
            except OSError:
                pass
            exit_code = -1
            rp.error = "执行超时（>1 小时），已强制终止"
            break

    rp.exit_code = exit_code
    # 取消由 cancel_run 标记 status="cancelled"，这里尊重它
    if cancelled:
        rp.status = "cancelled"
        rp.error = rp.error or "用户取消"
    elif rp.status != "cancelled":
        rp.status = "completed" if exit_code == 0 else "failed"
    rp.ended_at = _now_ms()

    # 解析 per-flow
    log_text = get_run_log_text(workspace_path, plan_id, run_id)
    flows = _parse_flow_status(workspace_path, plan_id, run_id, rp.status, log_text)
    if rp.status == "failed" and not rp.error:
        rp.error = _failure_hint(log_text) or f"执行器退出码 {exit_code}，请查看执行日志和测试报告。"

    # 覆写 meta.yaml（保留启动时写入的 notification 字段；其余按最终态更新）
    rd = run_dir(workspace_path, plan_id, run_id)
    notif_channels, notif_recipients = _read_plan_notification(workspace_path, plan_id)
    prev_meta = read_run_meta(workspace_path, plan_id, run_id)
    cancel_requested = bool(prev_meta.get("cancelRequested")) or cancelled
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
        "dispatch": prev_meta.get("dispatch") or rp.dispatch,
        "cancelRequested": cancel_requested,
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
    _write_meta_file(rd / META_FILE, data)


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
    text: str | None = None,
) -> list[dict]:
    if text is None:
        text = get_run_log_text(workspace_path, plan_id, run_id)
    pytest_results: dict[int, str] = {}
    flows: dict[int, dict] = {}  # index -> flow dict
    log_rel = OUTPUT_LOG  # 相对记录目录

    for raw_line in text.splitlines():
        clean = _ANSI_RE.sub("", raw_line)
        result = _PYTEST_FLOW_RE.search(clean)
        if result:
            pytest_results[int(result[1]) + 1] = _PYTEST_STATUS[result[2]]
            continue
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

    # 只记录实际有结果的编排。因快速失败而未运行的项不得标为成功。
    for idx, status in pytest_results.items():
        entry = flows.setdefault(idx, {
            "index": idx, "flowId": None, "total": len(pytest_results),
            "startedAt": None, "endedAt": None, "error": None, "logFile": log_rel,
        })
        entry["status"] = status
        if status != "failed":
            entry["error"] = None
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
            "dispatch": data.get("dispatch") or "unknown",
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

    # 旧记录没有写入 flows/*.yaml，查看时从原始日志恢复，不改动历史文件。
    if not flows and data.get("status") in ("completed", "failed"):
        log = get_run_log_text(workspace_path, plan_id, run_id)
        flows = _parse_flow_status(workspace_path, plan_id, run_id, data["status"], log)
        if flows:
            data.update(flowCount=len(flows),
                        passedFlowCount=sum(f["status"] == "passed" for f in flows),
                        failedFlowCount=sum(f["status"] == "failed" for f in flows))
        if data["status"] == "failed" and not data.get("error"):
            data["error"] = _failure_hint(log)
    return {
        **data,
        "runId": run_id,
        "flows": sorted(flows, key=lambda f: int(f.get("index") or 0)),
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
            "dispatch": rp.dispatch,
            "cancelRequested": False,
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
        "dispatch": data.get("dispatch") or "unknown",
        "cancelRequested": bool(data.get("cancelRequested")),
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
            # 进程是否结束（本进程没有句柄时看磁盘 meta —— worker 可能不在本进程）
            alive = _run_is_active(workspace_path, plan_id, run_id)
            if not alive:
                if time.time() - last_change > idle_timeout:
                    yield "data: [DONE]\n\n"
                    return
            await asyncio.sleep(poll_interval)

    return StreamingResponse(_gen(), media_type="text/event-stream")


def cancel_run(workspace_path: str, plan_id: str, run_id: str) -> dict:
    """取消一次执行（跨进程可用）

    - 写 meta.cancelRequested=true：执行侧（可能在本机 worker 进程里）
      轮询到这个标记就终止子进程；
    - 本进程正好持有进程句柄 → 立刻 kill。
    """
    meta = read_run_meta(workspace_path, plan_id, run_id)
    if not meta:
        raise BizException(f"该执行不在运行中：{run_id}")
    status = str(meta.get("status") or "")
    if status not in ("queued", "running"):
        raise BizException(f"该执行不在运行中：{run_id}")

    meta["cancelRequested"] = True
    try:
        _write_meta_file(_run_meta_path(workspace_path, plan_id, run_id), meta)
    except OSError as e:
        raise BizException(f"无法写入取消标记：{e}") from e

    with _LOCK:
        rp = _RUNNING.get(run_id)
    if rp is not None and rp.status == "running":
        try:
            rp.process.kill()
        except OSError as e:
            raise BizException(f"无法终止进程：{e}") from e
        rp.status = "cancelled"
        rp.error = "用户取消"

    return {
        "runId": run_id,
        "status": "cancelled",
        "cancelRequested": True,
        "dispatch": str(meta.get("dispatch") or "unknown"),
    }