"""automation_plan 模块业务逻辑

约定（与 Phase1 参考格式对齐）：
- 每个计划 = 一个子目录 + 内部 meta.yaml
  - 目录名: plan-{YYYYMMDD}-{HHMMSS}-{slug}（== meta.yaml 中的 id）
  - meta.yaml 顶层字段：
    id (= <dir-name>)
    name
    description
    priority (high | medium | low)
    environmentKey
    executionStrategy (serial | parallel)
    flows: [{sourceFlowId, sourceFlowFile, name, priority, tags}, ...]
    notification: {channels, recipients}   # V2 占位
    created_at: 'YYYY-MM-DD HH:MM:SS'
- updatedAt 派生自文件 mtime，不写入 YAML body
- id 即目录名 → API 路径 /api/automation-plans/{id} 用 dir_name 作 id
"""
from __future__ import annotations

import re
import shutil
import time
import uuid
from pathlib import Path
from typing import Any

import yaml

from app.core.exceptions import BizException, NotFound
from app.modules.automation_plan import _paths as paths
from app.modules.automation_flow import _paths as flow_paths


# ============================================================
# 工具
# ============================================================

def _now_ms() -> int:
    return int(time.time() * 1000)


def _now_str() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())


def _validate_id(plan_id: str) -> str:
    """校验计划 id：仅拦截路径穿越字符（id == 目录名，由 _paths.slugify 保证无非法字串）"""
    if not plan_id or any(ch in plan_id for ch in ("/", "\\", "..")):
        raise BizException(f"无效的计划 id：{plan_id!r}")
    return plan_id


def _read_yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data if isinstance(data, dict) else {}


def _write_yaml_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        yaml.safe_dump(
            data, f, allow_unicode=True,
            sort_keys=False, default_flow_style=False,
        )
    tmp.replace(path)


def _normalize_flows(raw: Any) -> list[dict]:
    """归一化 flows：每项至少含 sourceFlowId；其它字段默认"""
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    for f in raw:
        if not isinstance(f, dict):
            continue
        sfid = str(f.get("sourceFlowId") or f.get("id") or "").strip()
        if not sfid:
            continue
        tags = f.get("tags")
        if not isinstance(tags, list):
            tags = []
        out.append({
            "sourceFlowId": sfid,
            "sourceFlowFile": str(f.get("sourceFlowFile") or f"{sfid}.yaml"),
            "name": str(f.get("name") or ""),
            "priority": str(f.get("priority") or "medium"),
            "tags": [str(t) for t in tags],
        })
    return out


def _normalize_priority(p: Optional[str]) -> str:
    if p in ("high", "low"):
        return p
    return "medium"


def _normalize_strategy(s: Optional[str]) -> str:
    return "parallel" if s == "parallel" else "serial"


def _default_body(dir_name: str, name: str, description: str, now_str: str) -> dict:
    """新计划的 YAML 默认 body（V1 字段全部为空）"""
    return {
        "id": dir_name,
        "name": name,
        "description": description,
        "priority": "medium",
        "environmentKey": None,
        "executionStrategy": "serial",
        "flows": [],
        "notification": None,
        "created_at": now_str,
    }


# ============================================================
# 内部摘要 / 详情
# ============================================================

def _summary_from_dir(plan_dir: Path) -> dict:
    body = _read_yaml(plan_dir / paths.META_FILE)
    flows = _normalize_flows(body.get("flows"))
    stat = plan_dir.stat()
    return {
        "id": plan_dir.name,                 # == 目录名
        "name": str(body.get("name") or ""),
        "description": str(body.get("description") or ""),
        "priority": _normalize_priority(body.get("priority")),
        "flowCount": len(flows),
        "environmentKey": body.get("environmentKey"),
        "updatedAt": int(stat.st_mtime * 1000),
    }


def _flow_node_counts(workspace_path: str) -> dict:
    """读编排目录所有 yaml，返回 {flow_id: 节点数}

    节点数口径与编排模块一致：sum(case_flows[*].tasks 长度)。
    meta.yaml 不落节点数快照 → detail 时实时解析源编排回填。
    """
    counts: dict = {}
    root = Path(workspace_path) / flow_paths.DIR_NAME
    if not root.is_dir():
        return counts
    for p in root.glob(f"*{flow_paths.YAML_EXT}"):
        try:
            body = _read_yaml(p)
        except (OSError, UnicodeError, yaml.YAMLError):
            continue  # 缺失或无法解析的编排由执行前检查列出
        case_flows = body.get("case_flows")
        if not isinstance(case_flows, list):
            case_flows = []
        n = 0
        for cf in case_flows:
            tasks = cf.get("tasks") if isinstance(cf, dict) else None
            if isinstance(tasks, list):
                n += len(tasks)
        counts[p.stem] = n
    return counts


def _detail_from_dir(plan_dir: Path, workspace_path: str = "") -> dict:
    body = _read_yaml(plan_dir / paths.META_FILE)
    flows = _normalize_flows(body.get("flows"))
    if workspace_path:
        counts = _flow_node_counts(workspace_path)
        for f in flows:
            f["nodeCount"] = counts.get(f["sourceFlowId"], 0)
    stat = plan_dir.stat()
    return {
        "id": plan_dir.name,
        "name": str(body.get("name") or ""),
        "description": str(body.get("description") or ""),
        "priority": _normalize_priority(body.get("priority")),
        "flows": flows,
        "environmentKey": body.get("environmentKey"),
        "executionStrategy": _normalize_strategy(body.get("executionStrategy")),
        "notification": body.get("notification"),
        "flowCount": len(flows),
        "created_at": str(body.get("created_at") or ""),
        "updatedAt": int(stat.st_mtime * 1000),
    }


# ============================================================
# 对外接口
# ============================================================

def list_plans(workspace_path: str) -> list[dict]:
    """列出 AI-自动化测试计划 下所有计划的摘要（按 mtime 倒序）"""
    out: list[dict] = []
    for d in paths.list_plan_dirs(workspace_path):
        try:
            out.append(_summary_from_dir(d))
        except OSError:
            continue
    return out


def get_plan(workspace_path: str, plan_id: str) -> dict:
    """读单个计划的完整内容"""
    _validate_id(plan_id)
    d = paths.find_dir_by_id(workspace_path, plan_id)
    if d is None:
        raise NotFound(f"计划不存在：{plan_id}")
    return _detail_from_dir(d, workspace_path)


def create_plan(workspace_path: str, name: str, description: str, environment_key: str | None = None) -> dict:
    """新建一个空计划

    - id = 目录名 = plan-YYYYMMDD-HHMMSS-{slug}（冲突自动追加 -2/-3）
    - 默认字段全部为空：flows=[] / environmentKey=null / executionStrategy=serial
    - 写入 created_at = 当前时间
    """
    name = (name or "").strip()
    if not name:
        raise BizException("计划名称不能为空")
    description = (description or "").strip()

    base_dir_name = paths.build_plan_dir_name(name)
    dir_name = paths.unique_plan_dir_name(workspace_path, base_dir_name)

    plan_dir_path = paths.plan_dir(workspace_path, dir_name)
    try:
        plan_dir_path.mkdir(parents=True, exist_ok=False)
    except OSError as e:
        raise BizException(f"无法创建计划目录「{dir_name}」：{e}") from e

    body = _default_body(dir_name, name, description, _now_str())
    if environment_key:
        body["environmentKey"] = environment_key
    try:
        _write_yaml_atomic(plan_dir_path / paths.META_FILE, body)
    except OSError as e:
        try:
            plan_dir_path.rmdir()
        except OSError:
            pass
        raise BizException(f"无法写入 meta.yaml：{e}") from e

    return _summary_from_dir(plan_dir_path)


def update_plan(
    workspace_path: str,
    plan_id: str,
    name: str,
    description: str,
    priority: str,
    environmentKey: Any,
    executionStrategy: str,
    flows: list,
    notification: Any,
) -> dict:
    """保存计划（编辑视图：覆盖 name/description/priority/environmentKey/executionStrategy/flows/notification）

    - id 不可改（=目录名）
    - created_at 保留不变
    """
    _validate_id(plan_id)
    d = paths.find_dir_by_id(workspace_path, plan_id)
    if d is None:
        raise NotFound(f"计划不存在：{plan_id}")

    name = (name or "").strip()
    if not name:
        raise BizException("计划名称不能为空")
    description = (description or "").strip()
    priority = _normalize_priority(priority)
    executionStrategy = _normalize_strategy(executionStrategy)
    norm_flows = _normalize_flows(flows)

    env_val: Any = None
    if isinstance(environmentKey, str):
        env_val = environmentKey.strip() or None
    elif environmentKey is not None:
        env_val = environmentKey

    notif_val = notification if isinstance(notification, dict) else None

    meta_p = d / paths.META_FILE
    body = _read_yaml(meta_p)
    body["name"] = name
    body["description"] = description
    body["priority"] = priority
    body["environmentKey"] = env_val
    body["executionStrategy"] = executionStrategy
    body["flows"] = norm_flows
    body["notification"] = notif_val
    # id / created_at 不动

    _write_yaml_atomic(meta_p, body)
    return _summary_from_dir(d)


def delete_plan(workspace_path: str, plan_id: str) -> dict:
    """删除计划（删目录及其下 meta.yaml）"""
    _validate_id(plan_id)
    d = paths.find_dir_by_id(workspace_path, plan_id)
    if d is None:
        raise NotFound(f"计划不存在：{plan_id}")

    try:
        shutil.rmtree(d)
    except OSError as e:
        raise BizException(f"无法删除计划「{plan_id}」：{e}") from e

    return {
        "id": plan_id,
        "name": "",
        "description": "",
        "priority": "medium",
        "flowCount": 0,
        "environmentKey": None,
        "updatedAt": _now_ms(),
    }


def duplicate_plan(workspace_path: str, plan_id: str) -> dict:
    """基于已有计划复制一份（新目录 + name 追加 "-副本"）"""
    _validate_id(plan_id)
    src_dir = paths.find_dir_by_id(workspace_path, plan_id)
    if src_dir is None:
        raise NotFound(f"计划不存在：{plan_id}")

    src_meta = src_dir / paths.META_FILE
    body = _read_yaml(src_meta)
    base_name = str(body.get("name") or "")
    new_name = _next_copy_name(base_name)

    base_dir_name = paths.build_plan_dir_name(new_name)
    new_dir_name = paths.unique_plan_dir_name(workspace_path, base_dir_name)

    new_dir = paths.plan_dir(workspace_path, new_dir_name)
    try:
        new_dir.mkdir(parents=True, exist_ok=False)
    except OSError as e:
        raise BizException(f"无法创建副本目录「{new_dir_name}」：{e}") from e

    # 重置 id / created_at；其它字段保留
    body["id"] = new_dir_name
    body["name"] = new_name
    body["created_at"] = _now_str()

    try:
        _write_yaml_atomic(new_dir / paths.META_FILE, body)
    except OSError as e:
        try:
            new_dir.rmdir()
        except OSError:
            pass
        raise BizException(f"无法写入副本 meta.yaml：{e}") from e

    return _summary_from_dir(new_dir)


def _next_copy_name(base: str) -> str:
    """基于 base 算下一个副本名

    - 普通名称 → "{base}-副本"
    - 已含 "-副本" → "{base}-2"
    - 末尾是 "-副本-N" → 递增 N
    """
    text = (base or "").strip() or "未命名计划"
    m = re.search(r"-副本-(\d+)$", text)
    if m:
        n = int(m.group(1)) + 1
        return re.sub(r"-副本-\d+$", f"-副本-{n}", text)
    if text.endswith("-副本"):
        return f"{text}-2"
    return f"{text}-副本"
