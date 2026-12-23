"""manual_testcase_sync 模块业务逻辑

- determine_target_type(source_type, info)         → api/app/web/ui
- _build_apitest_request(case)                     → {url, method, headers, urlParams, bodyParams}
- _synthesize_uitest_steps(case)                   → list[str]   测试步骤
- _build_case_yaml(case, source, target)           → dict          整体 case yaml body
- sync_manual_to_automation(ws, source, module, case) → result dict
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path
from typing import Any

import yaml

from app.core.exceptions import BizException
from app.modules.manual_testcase_sync import _paths as paths
from app.modules.manual_testcase_sync.schemas import CasePayload


_ID_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")


# ============================================================
# 内部工具
# ============================================================

def _now_str() -> str:
    """'YYYY-MM-DD HH:MM:SS' 时间戳（与 Phase1 现有 yaml 格式对齐）"""
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _validate_case_id(case_id: str) -> str:
    """校验 case_id：字母/数字/下划线/连字符，16-64 位

    兼容常见 ID 格式（32 hex、UUID、自定义短 id 等）。
    仅拒绝：空、过长、含非法字符。
    """
    if not case_id or not _ID_RE.match(case_id):
        raise BizException(
            f"用例 id 必须是 16-64 位字母/数字/下划线/连字符，当前：{case_id!r}"
        )
    return case_id


def _validate_module_name(name: str) -> str:
    if not name or "/" in name or "\\" in name or name in (".", ".."):
        raise BizException(f"无效模块名：{name!r}")
    return name


def _info_lookup(info: Any, key: str) -> str:
    """从 info table 里查某字段的值（row[0]=字段名, row[1]=内容）"""
    if not info:
        return ""
    rows = getattr(info, "rows", None)
    if rows is None and isinstance(info, dict):
        rows = info.get("rows") or []
    for row in rows or []:
        if not row or len(row) < 2:
            continue
        if (row[0] or "").strip() == key:
            return (row[1] or "").strip()
    return ""


def _platform_to_target(platform: str) -> str:
    """平台字段 → 目标类型（仅用于 uitest）"""
    p = (platform or "").strip()
    if "安卓" in p or "android" in p.lower():
        return "app"
    if "浏览器" in p or "browser" in p.lower():
        return "web"
    return "ui"


def _atomic_write_yaml(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        yaml.safe_dump(
            data, f, allow_unicode=True,
            sort_keys=False, default_flow_style=False,
        )
    tmp.replace(path)


def _read_yaml_dict(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except OSError as e:
        raise BizException(f"读取 {path.name} 失败：{e}") from e
    except yaml.YAMLError as e:
        raise BizException(f"{path.name} 格式错误：{e}") from e
    return data if isinstance(data, dict) else {}


# ============================================================
# 核心逻辑
# ============================================================

def determine_target_type(source_type: str, info: Any) -> str:
    """根据 sourceType + info.平台 → 目标类型

    - apitest  → 'api'
    - uitest + 平台='安卓'   → 'app'
    - uitest + 平台='浏览器' → 'web'
    - uitest + (无平台/其他) → 'ui'
    """
    if source_type == "apitest":
        return "api"
    platform = _info_lookup(info, "平台")
    return _platform_to_target(platform)


def _table_to_kv_list(tbl: CaseTable | None) -> list[dict]:
    """把 markdown 表格 [[k, v, n?]] 转成 [{name, value, desc}] 列表

    跳过空行；desc 取 row[2]（若不存在则 ''）。
    """
    if not tbl or not tbl.rows:
        return []
    out: list[dict] = []
    for row in tbl.rows:
        if not row or not (row[0] or "").strip():
            continue
        out.append({
            "name": (row[0] or "").strip(),
            "value": (row[1] or "").strip(),
            "desc": (row[2] or "").strip(),
        })
    return out


def _build_apitest_request(case: CasePayload) -> dict:
    """按 Phase1 已有 yaml 格式构造 case_content.request"""
    url = ""
    method = ""
    if case.request and case.request.rows:
        for row in case.request.rows:
            if not row:
                continue
            k = (row[0] or "").strip()
            v = (row[1] or "").strip()
            if not k:
                continue
            if "URL" in k or "地址" in k:
                url = v
            elif "方法" in k:
                method = v

    req: dict = {"url": url, "method": method.upper() if method else "GET"}
    req["headers"] = _table_to_kv_list(case.headers)
    req["urlParams"] = _table_to_kv_list(case.urlParams)
    req["bodyParams"] = _table_to_kv_list(case.body)
    return req


def _synthesize_uitest_steps(case: CasePayload) -> list[str]:
    """uitest 直接用 steps 字段（测试步骤列表）"""
    return [(s or "").strip() for s in (case.steps or []) if (s or "").strip()]


def _build_case_yaml(case: CasePayload, source_type: str, target_type: str) -> dict:
    """按 Phase1 已有 yaml 格式组装 case body

    - apitest  → case_content.request: {url, method, headers, urlParams, bodyParams}
    - uitest   → case_content.steps: [str] （保留中文动作描述）
    """
    priority = _info_lookup(case.info, "优先级") or "P2"
    precondition = _info_lookup(case.info, "前置条件")
    expected = [
        (e.text or "").strip() for e in (case.expected or []) if (e.text or "").strip()
    ]

    if source_type == "apitest":
        case_content = {
            "request": _build_apitest_request(case),
            "expected": expected,
        }
    else:
        case_content = {
            "steps": _synthesize_uitest_steps(case),
            "expected": expected,
        }

    return {
        "case_id": case.id,
        "case_type": target_type,
        "case_priority": priority,
        "case_title": case.title,
        "case_precondition": precondition,
        "case_content": case_content,
        "updated_at": _now_str(),
    }


def sync_manual_to_automation(
    workspace_path: str,
    source_type: str,
    module_name: str,
    case: CasePayload,
) -> dict:
    """主入口：把单条手工用例同步到 AI-自动化测试用例/{target_type}/{module_name}/{case_id}.yaml + _index.yaml

    返回 dict 字段：
      - target_type / module_name
      - case_path   相对工作空间根的 yaml 路径
      - index_path  相对工作空间根的 _index.yaml 路径
      - updated     True=覆盖已存在条目；False=首次新增
    """
    _validate_case_id(case.id)
    _validate_module_name(module_name)

    info_dict = (
        case.info.model_dump() if case.info else {"header": [], "rows": []}
    )
    target_type = determine_target_type(source_type, info_dict)

    # 1) 写 case yaml
    case_yaml = _build_case_yaml(case, source_type, target_type)
    case_file = paths.module_case_path(workspace_path, target_type, module_name, case.id)
    _atomic_write_yaml(case_file, case_yaml)

    # 2) 写/更新 _index.yaml
    index_file = paths.auto_index_path(workspace_path, target_type)
    idx = _read_yaml_dict(index_file)
    updated = case.id in idx
    idx[case.id] = {
        "case_id": case.id,
        "case_title": case_yaml["case_title"],
        "case_path": f"{module_name}/{case.id}.yaml",
        "case_type": target_type,
        "case_priority": case_yaml["case_priority"],
        "updated_at": _now_str(),
    }
    _atomic_write_yaml(index_file, idx)

    return {
        "target_type": target_type,
        "module_name": module_name,
        "case_path": str(case_file.relative_to(workspace_path)).replace("\\", "/"),
        "index_path": str(index_file.relative_to(workspace_path)).replace("\\", "/"),
        "updated": updated,
    }