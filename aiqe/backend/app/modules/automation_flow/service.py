"""automation_flow 模块业务逻辑

约定（严格匹配 Phase1 参考 YAML schema）：
- 文件名 = case_flow 的 id（去 .yaml 后缀）
- 文件 body 顶层字段：
    name: str                  # 编排名称
    priority: str               # 优先级（默认 medium）
    tags: list[str]             # 标签
    description: str            # 说明（V1 新增字段，老文件无则默认 ""）
    case_flows: list[dict]      # 节点列表（含 id/title/priority/tags/tasks）

表格列派生：
- 编排名称  ← name
- 说明      ← description
- 节点数    ← sum(case_flows[*].tasks.length)
- 更新时间  ← 文件 mtime（不入 YAML body）
"""
from __future__ import annotations

import re
import time
import uuid
from pathlib import Path
from typing import Any

import yaml

from app.core.exceptions import BizException, NotFound
from app.modules.automation_flow import _paths as paths




# ============================================================
# 工具：时间 / YAML I/O / 通用校验
# ============================================================

def _now_ms() -> int:
    return int(time.time() * 1000)


def _validate_id(flow_id: str) -> str:
    """校验路径中传入的 id：仅拦截路径穿越字符，不做格式限制"""
    if not flow_id or any(ch in flow_id for ch in ("/", "\\", "..")):
        raise BizException(f"无效的编排 id：{flow_id!r}")
    return flow_id


def _read_yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data if isinstance(data, dict) else {}


def _write_yaml_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        yaml.safe_dump(
            data, f, allow_unicode=True,
            sort_keys=False, default_flow_style=False,
        )
    tmp.replace(path)


def _new_uuid() -> str:
    return str(uuid.uuid4())


def _count_tasks(case_flows: list[Any]) -> int:
    """统计 case_flows 下所有 task 的总数（容忍缺字段 / 字段类型异常）"""
    n = 0
    for cf in case_flows or []:
        if not isinstance(cf, dict):
            continue
        tasks = cf.get("tasks") or []
        if isinstance(tasks, list):
            n += len(tasks)
    return n


def _summary_from(path: Path) -> dict:
    """由 yaml 文件反推出表格摘要 dict"""
    flow_id = path.stem
    body = _read_yaml(path)
    case_flows = body.get("case_flows") or []
    if not isinstance(case_flows, list):
        case_flows = []
    stat = path.stat()
    return {
        "id": flow_id,
        "name": str(body.get("name") or ""),
        "description": str(body.get("description") or ""),
        "nodeCount": _count_tasks(case_flows),
        "updatedAt": int(stat.st_mtime * 1000),
    }


# ============================================================
# 对外接口
# ============================================================

def list_flows(workspace_path: str) -> list[dict]:
    """列出编排目录下所有 yaml 的摘要（按 mtime 倒序）"""
    out: list[dict] = []
    for p in paths.list_flow_file_paths(workspace_path):
        try:
            out.append(_summary_from(p))
        except OSError:
            # 单文件损坏不该阻塞列表；跳过
            continue
    return out


def get_flow(workspace_path: str, flow_id: str) -> dict:
    """读单个 yaml 的完整内容"""
    _validate_id(flow_id)
    p = paths.flow_file_path(workspace_path, flow_id)
    if not p.exists() or not p.is_file():
        raise NotFound(f"编排不存在：{flow_id}")
    body = _read_yaml(p)
    case_flows = body.get("case_flows") or []
    if not isinstance(case_flows, list):
        case_flows = []
    stat = p.stat()
    return {
        "id": flow_id,
        "name": str(body.get("name") or ""),
        "priority": str(body.get("priority") or paths.DEFAULT_PRIORITY),
        "tags": body.get("tags") if isinstance(body.get("tags"), list) else [],
        "description": str(body.get("description") or ""),
        "case_flows": case_flows,
        "nodeCount": _count_tasks(case_flows),
        "updatedAt": int(stat.st_mtime * 1000),
    }


def create_flow(workspace_path: str, name: str, description: str) -> dict:
    """新建一个空编排（V1：仅 name + description）"""
    name = (name or "").strip()
    if not name:
        raise BizException("编排名称不能为空")
    description = (description or "").strip()

    flow_id = _new_uuid()
    body: dict = {
        "name": name,
        "priority": paths.DEFAULT_PRIORITY,
        "tags": [],
        "description": description,
        "case_flows": [],
    }
    target = paths.flow_file_path(workspace_path, flow_id)
    if target.exists():
        # UUID 几乎不可能撞，但兜底一次
        raise BizException(f"UUID 冲突：{flow_id}，请重试")
    _write_yaml_atomic(target, body)
    return _summary_from(target)


def delete_flow(workspace_path: str, flow_id: str) -> dict:
    """删除编排（unlink 真实 yaml 文件）"""
    _validate_id(flow_id)
    p = paths.flow_file_path(workspace_path, flow_id)
    if not p.exists() or not p.is_file():
        raise NotFound(f"编排不存在：{flow_id}")
    try:
        p.unlink()
    except OSError as e:
        raise BizException(f"无法删除「{flow_id}」：{e}") from e
    return {
        "id": flow_id,
        "name": "",
        "description": "",
        "nodeCount": 0,
        "updatedAt": _now_ms(),
    }


def update_flow(
    workspace_path: str,
    flow_id: str,
    name: str,
    description: str,
    case_flows: list,
) -> dict:
    """保存编排（编辑视图用）

    - 校验 id、文件存在
    - 读老 body，保留 priority/tags（V1 不让编辑）
    - 覆盖 name/description/case_flows，写回原 yaml 文件
    - updatedAt = 文件 mtime（系统自动，无须手算）
    """
    _validate_id(flow_id)
    p = paths.flow_file_path(workspace_path, flow_id)
    if not p.exists() or not p.is_file():
        raise NotFound(f"编排不存在：{flow_id}")

    body = _read_yaml(p)
    body["name"] = (name or "").strip() or "未命名编排"
    body["description"] = (description or "").strip()
    body["case_flows"] = list(case_flows) if isinstance(case_flows, list) else []
    # priority / tags 保持不变（V1 表单不编辑它们）

    _write_yaml_atomic(p, body)
    return _summary_from(p)


def duplicate_flow(workspace_path: str, flow_id: str) -> dict:
    """基于已有编排复制一份（新 UUID、新文件名、name 后加 "-副本"）"""
    _validate_id(flow_id)
    src = paths.flow_file_path(workspace_path, flow_id)
    if not src.exists() or not src.is_file():
        raise NotFound(f"编排不存在：{flow_id}")

    body = _read_yaml(src)
    # name 后加 "-副本"，重复时按 -副本 / -副本-2 / -副本-3 ... 递增
    base_name = str(body.get("name") or "")
    new_name = _next_copy_name(base_name)

    new_id = _new_uuid()
    body["name"] = new_name
    # 不复用老 body 的 updated_at（这里没有这字段），保持现状即可

    target = paths.flow_file_path(workspace_path, new_id)
    if target.exists():
        raise BizException(f"UUID 冲突：{new_id}，请重试")
    _write_yaml_atomic(target, body)
    return _summary_from(target)


def _next_copy_name(base: str) -> str:
    """基于 base 算下一个副本名

    - 普通名称 → "{base}-副本"
    - 已含 "-副本" → "{base}-2"
    - 末尾是 "-副本-N" → 递增 N
    """
    text = (base or "").strip() or "未命名编排"
    # 末尾 "-副本-N"
    m = re.search(r"-副本-(\d+)$", text)
    if m:
        n = int(m.group(1)) + 1
        return re.sub(r"-副本-\d+$", f"-副本-{n}", text)
    # 末尾 "-副本"
    if text.endswith("-副本"):
        return f"{text}-2"
    return f"{text}-副本"
