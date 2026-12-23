"""dashboard_stats 模块业务逻辑

约定目录（与 workspace/presets.py 一致）：
<project.workspace_path>/
  ├── AI-测试用例/                手工测试用例（*.md）
  │     └── 多个 .md 文件，每个文件含 1..N 个 ## 用例
  │         ├── 测试模块 字段 → 模块分布
  │         └── 优先级 字段 → P0/P1/P2 分布
  ├── AI-自动化测试编排/          yaml 编排文件
  ├── AI-自动化测试计划/          plan-* 子目录（每个目录 = 1 个计划）
  └── AI-自动化测试报告/          plan-* / 时间戳 执行目录
        └── plan-<id>-<slug>/
              └── YYYYMMDD-HHMMSS/    单次执行
                    ├── meta.yaml (可选)
                    └── allure-results/*.json (AIQE 兼容)

执行统计的优先级：
  1) meta.yaml 中带 total + passed + failed  → 直接使用
  2) allure-results/*-result.json          → 统计 status
  3) summary.json                          → 解析 passed/failed/total
  4) 都缺 → 该次执行记 0 用例、0 通过、通过率 = 0
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import yaml

# ============================================================
# 路径常量
# ============================================================
MANUAL_DIR = "AI-测试用例"
ORCH_DIR = "AI-自动化测试编排"
PLAN_DIR = "AI-自动化测试计划"
REPORT_DIR = "AI-自动化测试报告"

# AI-自动化测试报告/plan-XXX/{YYYYMMDD-HHMMSS}/
_EXEC_TS_RE = re.compile(r"^\d{8}-\d{6}$")

# 用例 markdown 解析：每个 ## 开头的新用例（一级标题前面）
_H2_RE = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
# 表格行：| key | value |
_TBL_ROW_RE = re.compile(r"^\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|$")
# 优先级集合
_PRIORITY_KEYS = {"P0", "P1", "P2", "P3"}


# ============================================================
# 手工测试：解析 AI-测试用例/
# ============================================================

def _split_markdown_cases(text: str) -> list[str]:
    """按 ## 切片，每个块是一个用例的 markdown。"""
    # 找到所有 ## 行，按位置切片
    matches = list(_H2_RE.finditer(text))
    if not matches:
        return []
    blocks: list[str] = []
    for i, m in enumerate(matches):
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        blocks.append(text[start:end])
    return blocks


def _parse_case_fields(case_md: str) -> dict[str, str]:
    """从用例 markdown 中解析 模块/优先级 等键值对（基于 | key | value | 表格）"""
    out: dict[str, str] = {}
    for line in case_md.splitlines():
        m = _TBL_ROW_RE.match(line.strip())
        if not m:
            continue
        key = m.group(1).strip()
        val = m.group(2).strip()
        # 跳过表头 / 分隔行
        if key in ("字段", "---", "项目") or set(key) <= {"-", " ", "|"}:
            continue
        # 同 key 第一次出现优先
        if key not in out:
            out[key] = val
    return out


def _module_from_path(f: Path, root: Path) -> str | None:
    """用例文件的一级子目录名作为模块名兜底

    如 AI-测试用例/订单管理/x.md → 订单管理
    时间戳格式目录（如 20260917-170517）不算模块，返回 None
    直接放在根目录下则返回 None
    """
    try:
        rel = f.parent.relative_to(root)
    except ValueError:
        return None
    parts = [p for p in rel.parts if p and p != "."]
    if not parts:
        return None
    name = parts[0]
    if re.match(r"^\d{8}-\d{6}$", name):
        return None
    return name


def collect_manual_stats(workspace_path: str) -> dict[str, Any]:
    """手工测试统计：总数 + 模块分布 + 优先级分布

    兼容两种目录布局：
      - 用例 .md 直接放在 AI-测试用例/ 下
      - 按模块分子目录（如 AI-测试用例/订单管理/xxx.md），递归扫描
    """
    root = Path(workspace_path) / MANUAL_DIR
    total = 0
    file_count = 0
    by_module: dict[str, int] = defaultdict(int)
    by_priority: dict[str, int] = defaultdict(int)

    if not root.is_dir():
        return _build_manual_payload(by_module, by_priority, file_count=0)

    for f in sorted(root.rglob("*")):
        if not f.is_file():
            continue
        # 只看 markdown / yaml（兼容纯数据描述）；其他文件跳过
        if f.suffix.lower() not in (".md", ".markdown", ".yaml", ".yml"):
            continue
        try:
            content = f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue

        # 跳过 yaml/json（这些不是用例文档）
        if f.suffix.lower() in (".yaml", ".yml"):
            # 仅在含 'TC_' 时按 markdown 解析
            if "## " not in content:
                continue

        cases = _split_markdown_cases(content)
        # 仅当含至少 1 个被识别为"用例"的 ## 块时才计入文件数
        file_had_cases = False
        for case_md in cases:
            heading = _H2_RE.match(case_md)
            if not heading:
                continue
            fields = _parse_case_fields(case_md)
            h = heading.group(1)
            # 用例识别：标题含关键字，或块内带 用例编号/用例名称 字段（uitest 转换格式）
            looks_like_case = (
                h.startswith("TC_")
                or "用例" in h
                or "测试" in h
                or "案例" in h
                or "用例编号" in fields
                or "用例名称" in fields
            )
            if not looks_like_case:
                continue

            total += 1
            file_had_cases = True
            module = (
                fields.get("测试模块")
                or fields.get("模块")
                or _module_from_path(f, root)
                or "未分类"
            )
            priority = fields.get("优先级") or fields.get("Priority") or "未指定"
            # 标准化优先级
            priority = priority.strip().upper()
            if priority not in _PRIORITY_KEYS:
                priority = "其他"
            by_module[module] += 1
            by_priority[priority] += 1
        if file_had_cases:
            file_count += 1

    return _build_manual_payload(by_module, by_priority, file_count=file_count)


def _build_manual_payload(
    by_module: dict[str, int],
    by_priority: dict[str, int],
    file_count: int = 0,
) -> dict[str, Any]:
    """组装手工统计响应（保证稳定的字段顺序）"""
    module_items = sorted(
        [{"module": k, "count": v} for k, v in by_module.items()],
        key=lambda x: (-x["count"], x["module"]),
    )
    # 优先级固定顺序：P0 / P1 / P2 / P3 / 未指定 / 其他
    priority_order = ["P0", "P1", "P2", "P3", "未指定", "其他"]
    seen = set()
    priority_items: list[dict[str, Any]] = []
    for p in priority_order:
        if p in by_priority:
            priority_items.append({"priority": p, "count": by_priority[p]})
            seen.add(p)
    for p, v in by_priority.items():
        if p not in seen:
            priority_items.append({"priority": p, "count": v})
    return {
        "total": sum(v for v in by_module.values()),
        "fileCount": file_count,
        "byModule": module_items,
        "byPriority": priority_items,
    }


# ============================================================
# 自动化测试：编排 / 计划 / 报告
# ============================================================

def _list_yaml_files(root: Path) -> int:
    """统计某目录下（含 1 级子目录）所有 .yaml/.yml 文件数"""
    if not root.is_dir():
        return 0
    n = 0
    for f in root.rglob("*"):
        if f.is_file() and f.suffix.lower() in (".yaml", ".yml"):
            n += 1
    return n


def _list_plan_subdirs(root: Path) -> list[Path]:
    """列出某目录下所有 plan-* 子目录"""
    if not root.is_dir():
        return []
    return sorted([p for p in root.iterdir() if p.is_dir() and p.name.startswith("plan-")])


def _list_exec_subdirs(plan_dir: Path) -> list[Path]:
    """列出某个 plan-* 下所有 YYYYMMDD-HHMMSS 子目录（按目录名倒序）"""
    if not plan_dir.is_dir():
        return []
    items = [p for p in plan_dir.iterdir() if p.is_dir() and _EXEC_TS_RE.match(p.name)]
    items.sort(key=lambda p: p.name, reverse=True)
    return items


def _exec_id_to_text(exec_id: str) -> str:
    """YYYYMMDD-HHMMSS → YYYY-MM-DD HH:MM:SS"""
    if len(exec_id) == 15 and exec_id[8] == "-":
        return f"{exec_id[:4]}-{exec_id[4:6]}-{exec_id[6:8]} {exec_id[9:11]}:{exec_id[11:13]}:{exec_id[13:15]}"
    return exec_id


def _read_meta_yaml_simple(path: Path) -> dict[str, Any] | None:
    """极简 yaml 解析：只读 passed/failed/total/passRate/caseCount/startedAt/planName

    为避免引入 PyYAML 等额外依赖，用最朴素的正则解析：
        key: value
        key: 'value'
    """
    if not path.is_file():
        return None
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None

    out: dict[str, Any] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        # 去掉行内注释
        if "#" in line:
            # 仅当 # 不在引号内才视为注释（这里粗暴按首个 # 切）
            line = line.split("#", 1)[0].rstrip()
            if not line:
                continue
        if ":" not in line:
            continue
        k, _, v = line.partition(":")
        k = k.strip()
        v = v.strip()
        # 去引号
        if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
            v = v[1:-1]
        out[k] = v

    # 仅当含 passed/failed/total 之一才返回
    if not any(k in out for k in ("passed", "failed", "total", "passRate", "caseCount")):
        return None
    # 尝试数字转换
    def _to_int(v: Any) -> int | None:
        try:
            return int(str(v).strip())
        except (TypeError, ValueError):
            return None

    def _to_float(v: Any) -> float | None:
        try:
            return float(str(v).strip())
        except (TypeError, ValueError):
            return None

    result: dict[str, Any] = {}
    for k in ("passed", "passedCount", "failed", "failedCount", "skipped", "broken",
             "total", "caseCount", "duration_ms", "durationMs"):
        iv = _to_int(out.get(k))
        if iv is not None:
            result[k] = iv
    for k in ("passRate", "pass_rate", "successRate"):
        fv = _to_float(out.get(k))
        if fv is not None:
            result[k] = fv
    if "startedAt" in out:
        result["startedAt"] = out["startedAt"]
    if "planName" in out:
        result["planName"] = out["planName"]
    return result


def _read_execution_metrics(exec_dir: Path) -> dict[str, Any]:
    """读取一次执行的统计：total/passed/failed/skipped/passRate

    优先级：meta.yaml → allure-results/*.json → summary.json → 空
    """
    total = passed = failed = broken = skipped = 0
    started_at: str | None = None
    plan_name_hint: str | None = None

    # 1) meta.yaml
    meta = _read_meta_yaml_simple(exec_dir / "meta.yaml")
    if meta:
        total = meta.get("total") or meta.get("caseCount") or 0
        passed = meta.get("passed") or meta.get("passedCount") or 0
        failed = meta.get("failed", meta.get("failedCount")) or 0
        broken = (meta.get("broken") or 0) if "failed" in meta or "failedCount" not in meta else 0
        skipped = meta.get("skipped") or 0
        # 如果 meta 里没有 passRate，自己算
        if "passRate" in meta:
            pass_rate = float(meta["passRate"])
        elif total > 0:
            pass_rate = round((passed / total), 4)
        else:
            pass_rate = 0.0
        if "startedAt" in meta:
            started_at = meta["startedAt"]
        if "planName" in meta:
            plan_name_hint = meta["planName"]
        return {
            "total": total,
            "passed": passed,
            "failed": failed,
            "broken": broken,
            "skipped": skipped,
            "passRate": pass_rate,
            "startedAt": started_at,
            "planNameHint": plan_name_hint,
            "source": "meta.yaml",
        }

    # 2) allure-results/*.json
    allure_dir = exec_dir / "allure-results"
    if allure_dir.is_dir():
        for f in allure_dir.iterdir():
            if not f.is_file() or not f.name.endswith(".json"):
                continue
            if f.name.endswith("-container.json") or f.name.endswith("-attachment.json"):
                continue
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                continue
            if not isinstance(data, dict):
                continue
            total += 1
            status = str(data.get("status") or "").lower()
            if status == "passed":
                passed += 1
            elif status == "failed":
                failed += 1
            elif status == "broken":
                broken += 1
            elif status == "skipped":
                skipped += 1
            # 取最早 start 作为本次执行开始时间
            s = data.get("start")
            if isinstance(s, int) and (started_at is None or s < started_at):
                started_at = s
        if total > 0:
            pass_rate = round((passed / total), 4)
            return {
                "total": total,
                "passed": passed,
                "failed": failed,
                "broken": broken,
                "skipped": skipped,
                "passRate": pass_rate,
                "startedAt": started_at,
                "planNameHint": None,
                "source": "allure-results",
            }

    # 3) summary.json
    summary = exec_dir / "summary.json"
    if summary.is_file():
        try:
            data = json.loads(summary.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            data = {}
        if isinstance(data, dict):
            total = int(data.get("total") or data.get("caseCount") or 0)
            passed = int(data.get("passed") or data.get("passedCount") or 0)
            failed = int(data.get("failed", data.get("failedCount")) or 0)
            skipped = int(data.get("skipped") or 0)
            broken = int(data.get("broken") or 0) if "failed" in data or "failedCount" not in data else 0
            started_at = data.get("startedAt") or data.get("started_at")
        if total > 0:
            pass_rate = round((passed / total), 4)
            return {
                "total": total,
                "passed": passed,
                "failed": failed,
                "broken": broken,
                "skipped": skipped,
                "passRate": pass_rate,
                "startedAt": started_at,
                "planNameHint": None,
                "source": "summary.json",
            }

    # 4) 全无 → 空
    return {
        "total": 0,
        "passed": 0,
        "failed": 0,
        "broken": 0,
        "skipped": 0,
        "passRate": 0.0,
        "startedAt": None,
        "planNameHint": None,
        "source": "empty",
    }


def _plan_name(plan_dir: Path, workspace: Path, executions: list[Path]) -> str:
    """优先使用最近一次执行记录的计划名，兼容仅保留 YAML 的项目。"""
    if executions:
        try:
            props = (executions[0] / "environment.properties").read_text(encoding="utf-8-sig")
            for line in props.splitlines():
                key, _, value = line.partition("=")
                if key.strip() == "plan.name" and value.strip():
                    return value.strip()
        except (OSError, UnicodeError):
            pass
    for folder in (plan_dir, workspace / PLAN_DIR / plan_dir.name):
        try:
            meta = yaml.safe_load((folder / "meta.yaml").read_text(encoding="utf-8"))
        except (OSError, UnicodeError, yaml.YAMLError):
            continue
        if isinstance(meta, dict):
            name = meta.get("planName") or meta.get("name")
            if isinstance(name, str) and name.strip():
                return name.strip()
    return plan_dir.name


def collect_automation_stats(workspace_path: str) -> dict[str, Any]:
    """自动化测试统计：编排文件数 / 计划数 / 执行累计 / 通过率 / 最近 10 次"""
    ws = Path(workspace_path)

    # 1) AI-自动化测试编排/  下所有 yaml
    orchestration_files = _list_yaml_files(ws / ORCH_DIR)

    # 2) AI-自动化测试计划/  下 plan-* 子目录
    plan_dirs = _list_plan_subdirs(ws / PLAN_DIR)
    plans = len(plan_dirs)
    current_ids = {d.name for d in plan_dirs if (d / "meta.yaml").is_file()}

    # 3) AI-自动化测试报告/  下所有执行
    report_dirs = _list_plan_subdirs(ws / REPORT_DIR)
    executions_total = 0
    cases_total = 0
    passed_total = 0
    failed_total = 0
    last_executions: list[dict[str, Any]] = []

    for plan_dir in report_dirs:
        plan_id = plan_dir.name
        executions = _list_exec_subdirs(plan_dir)
        plan_name = _plan_name(plan_dir, ws, executions)
        for exec_dir in executions:
            exec_id = exec_dir.name
            metrics = _read_execution_metrics(exec_dir)
            executions_total += 1
            cases_total += metrics["total"]
            passed_total += metrics["passed"]
            # 与报告页一致，执行中断计入失败，跳过的用例单独处理。
            failed = metrics["failed"] + metrics["broken"]
            failed_total += failed
            last_executions.append({
                "planId": plan_id,
                "planName": metrics.get("planNameHint") or plan_name,
                "historicalPlan": plan_id not in current_ids,
                "execId": exec_id,
                "execTime": _exec_id_to_text(exec_id),
                "startedAt": metrics.get("startedAt"),
                "total": metrics["total"],
                "passed": metrics["passed"],
                "failed": failed,
                "passRate": metrics["passRate"],
            })

    # 整体通过率
    overall_pass_rate = round((passed_total / cases_total), 4) if cases_total > 0 else 0.0

    # 最近 10 次：按时间排序（execId YYYYMMDD-HHMMSS 可直接字典序排序 = 时间顺序）
    last_executions.sort(key=lambda x: x["execId"], reverse=True)
    last10 = last_executions[:10]

    return {
        "orchestrationFiles": orchestration_files,
        "plans": plans,
        "executions": executions_total,
        "cases": cases_total,
        "passedCases": passed_total,
        "failedCases": failed_total,
        "passRate": overall_pass_rate,
        "lastExecutions": last10,
    }


# ============================================================
# 入口：聚合
# ============================================================

def collect_stats(workspace_path: str) -> dict[str, Any]:
    """聚合当前项目的全部统计

    workspace_path 为空时返回零值（前端兜底）
    """
    if not workspace_path or not Path(workspace_path).is_dir():
        return {
            "manual": {"total": 0, "fileCount": 0, "byModule": [], "byPriority": []},
            "automation": {
                "orchestrationFiles": 0,
                "plans": 0,
                "executions": 0,
                "cases": 0,
                "passedCases": 0,
                "failedCases": 0,
                "passRate": 0,
                "lastExecutions": [],
            },
        }
    return {
        "manual": collect_manual_stats(workspace_path),
        "automation": collect_automation_stats(workspace_path),
    }
