"""automation_report 模块业务逻辑

约定（与 Phase1 参考目录对齐）：
<project.workspace_path>/AI-自动化测试报告/
  └── plan-{...}-{slug}/                  # 测试计划
        └── {YYYYMMDD-HHMMSS}/            # 单次执行
              ├── environment.properties  # plan.id / plan.name / plan.flow.* 等
              ├── test_plan-*.py
              ├── allure-results/         # 含 -result.json（每个用例一个）+ -container.json
              └── allure-report/          # Allure 静态报告

数据来源约定：
- 计划名：从 environment.properties 的 plan.name 读取；目录名仅做 ID 用
- 用例数：allure-results/ 下 *-result.json 的个数（每个文件 = 一个用例）
- 状态：每个 result.json 的 status 字段（passed / failed / broken / skipped / unknown）
- 耗时：所有 result.json 中 max(stop) - min(start)
- 通过率：passed / caseCount
- 失败率：(failed + broken) / caseCount
- 单次执行汇总状态：全部 passed → passed；全部 failed/broken → broken；混合 → mixed；无用例 → unknown
"""
from __future__ import annotations

import io
import json
import shutil
import time
import zipfile
from pathlib import Path
from typing import Any

from app.core.exceptions import BizException, NotFound
from app.modules.automation_report import _artifact as artifact
from app.modules.automation_report import _paths as paths


# ============================================================
# 工具
# ============================================================

def _now_ms() -> int:
    return int(time.time() * 1000)


def _validate_id(value: str, kind: str = "id") -> str:
    """校验路径安全：禁止 / \\ .. 等"""
    if not value or any(ch in value for ch in ("/", "\\", "..")):
        raise BizException(f"无效的{kind}：{value!r}")
    return value


def _parse_properties_file(path: Path) -> dict[str, str]:
    """解析 java-style properties 文件（key=value，每行一项）"""
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    try:
        with path.open("r", encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" not in line:
                    continue
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    except OSError:
        return out
    return out


def _format_duration(ms: int) -> str:
    """毫秒 → 可读字符串（Xm Ys / Y.Zs / Yms）"""
    if ms <= 0:
        return "0s"
    if ms < 1000:
        return f"{ms}ms"
    total_s = ms / 1000.0
    if total_s < 60:
        # < 1 分钟：X.Xs
        return f"{total_s:.1f}s"
    total_s_rounded = round(total_s)
    m = total_s_rounded // 60
    s = total_s_rounded - m * 60
    return f"{m}m{s}s"


def _exec_id_to_text(exec_id: str) -> str:
    """YYYYMMDD-HHMMSS → YYYY-MM-DD HH:MM:SS"""
    if len(exec_id) == 15 and exec_id[8] == "-":
        return f"{exec_id[:4]}-{exec_id[4:6]}-{exec_id[6:8]} {exec_id[9:11]}:{exec_id[11:13]}:{exec_id[13:15]}"
    return exec_id


def _safe_div(a: float, b: float) -> float:
    if b <= 0:
        return 0.0
    return round(a / b, 4)


def _slim_steps(raw_steps: Any, depth: int = 0) -> list[dict]:
    """将 allure 原始 steps 递归精简为 {name, status, durationMs, steps}

    限制：层级 ≤ 6、每层步骤数 ≤ 200，防止异常大文件拖垮响应
    """
    if not isinstance(raw_steps, list) or depth >= 6:
        return []
    out: list[dict] = []
    for s in raw_steps[:200]:
        if not isinstance(s, dict):
            continue
        start = s.get("start")
        stop = s.get("stop")
        duration = s.get("duration")
        try:
            if duration is not None:
                dur = max(0, int(duration))
            elif start is not None and stop is not None:
                dur = max(0, int(stop) - int(start))
            else:
                dur = 0
        except (TypeError, ValueError):
            dur = 0
        out.append({
            "name": str(s.get("name") or "(未命名步骤)"),
            "status": str(s.get("status") or "unknown").lower(),
            "durationMs": dur,
            "steps": _slim_steps(s.get("steps"), depth + 1),
        })
    return out


def _slim_status_details(data: dict) -> dict[str, str]:
    """提取 allure statusDetails（失败/中断信息），超长截断"""
    sd = data.get("statusDetails")
    if not isinstance(sd, dict):
        return {}
    out: dict[str, str] = {}
    message = str(sd.get("message") or "").strip()
    trace = str(sd.get("trace") or "").strip()
    if message:
        out["message"] = message[:4000]
    if trace:
        out["trace"] = trace[:8000]
    return out


def _slim_parameters(raw: Any) -> list[dict]:
    """提取用例参数 [{name, value}]"""
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    for p in raw[:50]:
        if isinstance(p, dict) and p.get("name"):
            val = p.get("value")
            out.append({
                "name": str(p.get("name")),
                "value": "" if val is None else str(val),
            })
    return out


# ============================================================
# 单次执行：读取 allure-results 聚合
# ============================================================

def _read_execution_metrics(exec_path: Path, include_details: bool = False) -> dict[str, Any]:
    """读取单次执行的统计数据

    返回：
      caseCount: 用例总数（result.json 个数）
      passedCount / failedCount / skippedCount / unknownCount
      durationMs / durationText
      status: passed / failed / broken / mixed / unknown
      cases: [{name, status, durationMs, start, stop}, ...] 详情
      startMin / startMax

    include_details=True 时（仅详情接口使用），cases 额外携带：
      steps: [{name, status, durationMs, steps}, ...]（递归精简）
      statusDetails: {message, trace}
      parameters: [{name, value}]
    """
    results_dir = exec_path / "allure-results"
    case_count = 0
    passed = failed = broken = skipped = unknown = 0
    case_list: list[dict] = []
    start_min: int | None = None
    stop_max: int | None = None

    if results_dir.is_dir():
        for f in sorted(results_dir.iterdir()):
            if not f.is_file():
                continue
            name = f.name
            # 只看 .json；排除 allure 容器 / 附件 / 自身
            if not name.endswith(".json"):
                continue
            if name.endswith("-container.json"):
                continue
            if name.endswith("-attachment.json"):
                continue
            # 其他 .json（含 Allure 标准 -result.json + 自定义 result-*.json）视为用例结果
            try:
                with f.open("r", encoding="utf-8") as fp:
                    data = json.load(fp)
            except (OSError, json.JSONDecodeError):
                continue

            case_count += 1
            status = str(data.get("status") or "unknown").lower()
            if status == "passed":
                passed += 1
            elif status == "failed":
                failed += 1
            elif status == "broken":
                broken += 1
            elif status == "skipped":
                skipped += 1
            else:
                unknown += 1

            start_val = data.get("start")
            stop_val = data.get("stop")
            try:
                start_int = int(start_val) if start_val is not None else 0
                stop_int = int(stop_val) if stop_val is not None else 0
            except (TypeError, ValueError):
                start_int = stop_int = 0

            if start_int > 0 and (start_min is None or start_int < start_min):
                start_min = start_int
            if stop_int > 0 and (stop_max is None or stop_int > stop_max):
                stop_max = stop_int

            case_item = {
                "name": str(data.get("name") or ""),
                "status": status,
                "uuid": str(data.get("uuid") or ""),
                "historyId": str(data.get("historyId") or ""),
                "start": start_int,
                "stop": stop_int,
                "durationMs": max(0, stop_int - start_int) if (start_int > 0 and stop_int > 0) else 0,
            }
            if include_details:
                case_item["steps"] = _slim_steps(data.get("steps"))
                case_item["statusDetails"] = _slim_status_details(data)
                case_item["parameters"] = _slim_parameters(data.get("parameters"))
            case_list.append(case_item)

    duration_ms = 0
    if start_min is not None and stop_max is not None and stop_max > start_min:
        duration_ms = stop_max - start_min

    # 汇总状态：全部 passed → passed；全部 failed/broken → broken；混合 → mixed；无用例 → unknown
    fail_total = failed + broken
    if case_count == 0:
        overall = "unknown"
    elif fail_total == 0 and passed == case_count:
        overall = "passed"
    elif passed == 0:
        overall = "broken"
    else:
        overall = "mixed"

    return {
        "caseCount": case_count,
        "passedCount": passed,
        "failedCount": fail_total,        # 失败 = failed + broken
        "rawFailedCount": failed,
        "rawBrokenCount": broken,
        "skippedCount": skipped,
        "unknownCount": unknown,
        "durationMs": duration_ms,
        "durationText": _format_duration(duration_ms),
        "status": overall,
        "cases": case_list,
        "startMin": start_min,
        "stopMax": stop_max,
    }


def _build_execution_summary(
    plan_id: str,
    plan_name: str,
    exec_path: Path,
    workspace_path: str = "",
    project_id: str = "",
) -> dict[str, Any]:
    """构造 ExecutionSummary dict（含产物下载链接）"""
    exec_id = exec_path.name
    metrics = _read_execution_metrics(exec_path)
    summary = {
        "id": exec_id,
        "planId": plan_id,
        "planName": plan_name,
        "executionAt": _exec_id_to_text(exec_id),
        "caseCount": metrics["caseCount"],
        "passedCount": metrics["passedCount"],
        "failedCount": metrics["failedCount"],
        "durationMs": metrics["durationMs"],
        "durationText": metrics["durationText"],
        "status": metrics["status"],
    }
    # 产物：上传到对象存储 + 预签名下载链接（MinIO 不可用时为空串）
    summary.update(artifact.execution_artifact_info(
        workspace_path, project_id, plan_id, exec_path
    ))
    return summary


# ============================================================
# 计划：聚合执行列表
# ============================================================

def _read_plan_name(plan_path: Path) -> str:
    """从 environment.properties 读 plan.name；缺失则返回目录名"""
    # 取最近一个 execution 目录的 environment.properties
    exec_dirs = paths.list_execution_dirs(plan_path)
    if exec_dirs:
        props = _parse_properties_file(exec_dirs[0] / "environment.properties")
        name = props.get("plan.name", "").strip()
        if name:
            return name
    # 兜底：去掉 plan-{ts}- 前缀
    return plan_path.name


def _build_plan_summary(plan_path: Path) -> dict[str, Any]:
    """构造 PlanSummary dict（含统计）"""
    plan_id = plan_path.name
    name = _read_plan_name(plan_path)
    exec_dirs = paths.list_execution_dirs(plan_path)

    total_cases = 0
    total_passed = 0
    total_failed = 0
    last_exec_id: str | None = None

    for ed in exec_dirs:
        m = _read_execution_metrics(ed)
        total_cases += m["caseCount"]
        total_passed += m["passedCount"]
        total_failed += m["failedCount"]
        if last_exec_id is None or ed.name > last_exec_id:
            last_exec_id = ed.name

    pass_rate = _safe_div(total_passed, total_cases)
    fail_rate = _safe_div(total_failed, total_cases)

    try:
        mtime_ms = int(plan_path.stat().st_mtime * 1000)
    except OSError:
        mtime_ms = 0

    return {
        "id": plan_id,
        "name": name,
        "dirName": plan_id,
        "executionCount": len(exec_dirs),
        "passRate": pass_rate,
        "failRate": fail_rate,
        "lastExecutionAt": last_exec_id,
        "updatedAt": mtime_ms,
    }


# ============================================================
# 对外 API
# ============================================================

def list_plans(workspace_path: str) -> list[dict]:
    """列出所有计划（含汇总统计）"""
    out: list[dict] = []
    for d in paths.list_plan_dirs(workspace_path):
        try:
            out.append(_build_plan_summary(d))
        except OSError:
            continue
    return out


def get_plan_detail(workspace_path: str, plan_id: str, project_id: str = "") -> dict:
    """读单个计划的详情：汇总 + 所有执行列表"""
    _validate_id(plan_id, "plan_id")
    plan_path = paths.plan_dir(workspace_path, plan_id)
    if plan_path is None:
        raise NotFound(f"测试计划不存在：{plan_id}")

    plan = _build_plan_summary(plan_path)
    name = plan["name"]

    executions: list[dict] = []
    for ed in paths.list_execution_dirs(plan_path):
        try:
            executions.append(_build_execution_summary(
                plan_id, name, ed, workspace_path, project_id
            ))
        except OSError:
            continue
    return {
        "plan": plan,
        "executions": executions,
    }


def get_execution_detail(
    workspace_path: str,
    plan_id: str,
    exec_id: str,
    project_id: str = "",
) -> dict:
    """读单次执行详情（含用例列表 + 产物下载链接）"""
    _validate_id(plan_id, "plan_id")
    _validate_id(exec_id, "exec_id")
    plan_path = paths.plan_dir(workspace_path, plan_id)
    if plan_path is None:
        raise NotFound(f"测试计划不存在：{plan_id}")
    exec_path = paths.execution_dir(plan_path, exec_id)
    if exec_path is None:
        raise NotFound(f"执行记录不存在：{exec_id}")

    name = _read_plan_name(plan_path)
    # 详情接口：附带用例步骤 / 失败信息 / 参数
    metrics = _read_execution_metrics(exec_path, include_details=True)

    # 取最新的 environment.properties（同名取最近修改的）
    env_props = _parse_properties_file(exec_path / "environment.properties")

    detail = {
        "id": exec_id,
        "planId": plan_id,
        "planName": name,
        "executionAt": _exec_id_to_text(exec_id),
        "caseCount": metrics["caseCount"],
        "passedCount": metrics["passedCount"],
        "failedCount": metrics["failedCount"],
        "durationMs": metrics["durationMs"],
        "durationText": metrics["durationText"],
        "status": metrics["status"],
        "cases": metrics["cases"],
        "environment": env_props,
    }
    # 产物：上传到对象存储 + 预签名下载链接（MinIO 不可用时为空串）
    detail.update(artifact.execution_artifact_info(
        workspace_path, project_id, plan_id, exec_path
    ))
    return detail


def build_custom_report(
    workspace_path: str,
    plan_id: str,
    exec_id: str,
    project_id: str = "",
) -> dict:
    """构造自封装 HTML 报告数据"""
    detail = get_execution_detail(workspace_path, plan_id, exec_id, project_id)
    case_count = detail["caseCount"]
    return {
        "planId": detail["planId"],
        "planName": detail["planName"],
        "executionId": detail["id"],
        "executionAt": detail["executionAt"],
        "caseCount": case_count,
        "passedCount": detail["passedCount"],
        "failedCount": detail["failedCount"],
        "durationMs": detail["durationMs"],
        "durationText": detail["durationText"],
        "status": detail["status"],
        "passRate": _safe_div(detail["passedCount"], case_count),
        "failRate": _safe_div(detail["failedCount"], case_count),
        "cases": detail["cases"],
        "raw": {"environment": detail.get("environment", {})},
        "artifactObject": detail.get("artifactObject", ""),
        "downloadUrl": detail.get("downloadUrl", ""),
    }


def get_download_link(
    workspace_path: str,
    plan_id: str,
    exec_id: str,
    project_id: str = "",
) -> dict:
    """取一次执行的产物下载链接（预签名链接有有效期，用本接口换新的）"""
    _validate_id(plan_id, "plan_id")
    _validate_id(exec_id, "exec_id")
    plan_path = paths.plan_dir(workspace_path, plan_id)
    if plan_path is None:
        raise NotFound(f"测试计划不存在：{plan_id}")
    exec_path = paths.execution_dir(plan_path, exec_id)
    if exec_path is None:
        raise NotFound(f"执行记录不存在：{exec_id}")

    info = artifact.execution_artifact_info(
        workspace_path, project_id, plan_id, exec_path
    )
    return {
        "planId": plan_id,
        "executionId": exec_id,
        "artifactObject": info["artifactObject"],
        "downloadUrl": info["downloadUrl"],
        "expiresInSeconds": artifact.LINK_TTL_SECONDS,
    }


def delete_execution(workspace_path: str, plan_id: str, exec_id: str) -> dict:
    """删除一次执行（删目录）"""
    _validate_id(plan_id, "plan_id")
    _validate_id(exec_id, "exec_id")
    plan_path = paths.plan_dir(workspace_path, plan_id)
    if plan_path is None:
        raise NotFound(f"测试计划不存在：{plan_id}")
    exec_path = paths.execution_dir(plan_path, exec_id)
    if exec_path is None:
        raise NotFound(f"执行记录不存在：{exec_id}")

    try:
        shutil.rmtree(exec_path)
    except OSError as e:
        raise BizException(f"删除失败：{e}") from e

    return {"planId": plan_id, "deletedExecutionId": exec_id}


def build_execution_zip(workspace_path: str, plan_id: str, exec_id: str) -> tuple[bytes, str]:
    """打包一次执行的整个目录为 zip，返回 (bytes, filename)"""
    _validate_id(plan_id, "plan_id")
    _validate_id(exec_id, "exec_id")
    plan_path = paths.plan_dir(workspace_path, plan_id)
    if plan_path is None:
        raise NotFound(f"测试计划不存在：{plan_id}")
    exec_path = paths.execution_dir(plan_path, exec_id)
    if exec_path is None:
        raise NotFound(f"执行记录不存在：{exec_id}")

    buf = io.BytesIO()
    # 文件名用 zip 后缀；压缩级别 6 平衡速度/体积
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        # 跳过 __pycache__（无意义）
        for root, dirs, files in _walk_no_pycache(exec_path):
            for fname in files:
                fp = Path(root) / fname
                arcname = fp.relative_to(exec_path.parent).as_posix()
                zf.write(fp, arcname)
    return buf.getvalue(), f"report-{plan_id}-{exec_id}.zip"


def _walk_no_pycache(root: Path):
    """Path.walk 但过滤 __pycache__"""
    for parent, dirs, files in _walk_gen(root):
        # in-place 过滤
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        yield parent, dirs, files


def _walk_gen(root: Path):
    """简单 walk 生成器（与 Path.walk 行为一致，兼容旧 Python）"""
    dirs: list[str] = []
    files: list[str] = []
    try:
        for entry in root.iterdir():
            if entry.is_dir():
                dirs.append(entry.name)
            else:
                files.append(entry.name)
    except OSError:
        return
    yield root, dirs, files
    for dname in dirs:
        yield from _walk_gen(root / dname)
