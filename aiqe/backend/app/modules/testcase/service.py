"""testcase 模块业务逻辑

- list_types(ws)：列出 AI-自动化测试用例/ 下的合法类型目录
- list_cases(ws, type)：读 {type}/_index.yaml + 每个 case 文件，提取摘要
- get_case_detail(ws, type, case_id)：先在 _index.yaml 找 case_id 对应的 case_path，再读实际 yaml
- 安全：所有路径校验；类型名按 _TYPE_NAME_RE 限制；case_path 拒绝 .. 与绝对路径
- 异常：OSError / 不存在 / 格式错 一律抛 BizException（让前端显示可读信息）
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from app.core.exceptions import BizException, NotFound
from app.modules.testcase import _paths as paths
from app.modules.testcase.schemas import (
    TestCaseDetail,
    TestCaseListItem,
    TestCaseTypeItem,
)


# ============================================================
# 内部工具
# ============================================================

def _validate_type(type_name: str) -> str:
    if not type_name or not paths.is_valid_type_name(type_name):
        raise BizException(f"无效的测试用例类型：{type_name!r}")
    return type_name


def _read_index(type_dir_path: Path) -> dict:
    """读 _index.yaml；不存在返回 {}"""
    idx = type_dir_path / paths.INDEX_FILE
    if not idx.exists():
        return {}
    try:
        with idx.open("r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except OSError as e:
        raise BizException(f"读取索引文件失败：{e}") from e
    except yaml.YAMLError as e:
        raise BizException(f"索引文件格式错误：{e}") from e
    return data if isinstance(data, dict) else {}


def _validate_rel_path(rel: str) -> str:
    """拒绝绝对路径与 .. 逃逸"""
    if not rel or rel.startswith("/") or rel.startswith("\\"):
        raise BizException(f"非法路径（绝对路径）：{rel!r}")
    parts = [p for p in rel.replace("\\", "/").split("/") if p and p != "."]
    if any(p == ".." for p in parts):
        raise BizException(f"非法路径（含 ..）：{rel!r}")
    return "/".join(parts)


def _read_case_meta(case_file: Path) -> dict:
    """读单个用例 yaml 的关键字段，缺字段补默认；读失败抛 BizException"""
    if not case_file.exists():
        raise NotFound(f"用例文件不存在：{case_file.name}")
    try:
        with case_file.open("r", encoding="utf-8") as f:
            raw = f.read()
        data = yaml.safe_load(raw)
    except OSError as e:
        raise BizException(f"读取用例文件失败：{e}") from e
    except yaml.YAMLError as e:
        raise BizException(f"用例 yaml 解析失败：{e}") from e
    data = data if isinstance(data, dict) else {}
    return {"data": data, "raw": raw}


# ============================================================
# 对外接口
# ============================================================

def list_types(workspace_path: str) -> list[dict]:
    """列出 AI-自动化测试用例/ 下的类型目录，含每个类型下 _index.yaml 的计数"""
    root = paths.testcase_root(workspace_path)
    if not root.exists():
        raise BizException(
            f"工作空间下未找到「{paths.DIR_NAME}」目录，请先在工作空间里准备好测试用例"
        )
    items: list[dict] = []
    for t in paths.list_type_names(workspace_path):
        idx = _read_index(paths.type_dir(workspace_path, t))
        items.append(TestCaseTypeItem(
            name=t,
            count=len(idx),
        ).model_dump())
    return items


def list_cases(workspace_path: str, type_name: str) -> list[dict]:
    """列出指定 type 下的所有用例（从 _index.yaml + 每个 case yaml 提取标题）"""
    _validate_type(type_name)
    td = paths.type_dir(workspace_path, type_name)
    if not td.exists():
        raise NotFound(f"测试用例类型目录不存在：{type_name}")

    idx = _read_index(td)
    if not idx:
        return []

    out: list[dict] = []
    for case_id, entry in idx.items():
        if not isinstance(case_id, str) or not isinstance(entry, dict):
            continue
        rel = entry.get("case_path")
        if not isinstance(rel, str) or not rel.strip():
            continue
        rel = _validate_rel_path(rel)
        # 单个用例读失败：跳过该条而不是全量失败（让前端尽量能看到其它）
        try:
            case_file = td / rel
            meta = _read_case_meta(case_file)
            data = meta["data"]
            out.append(TestCaseListItem(
                case_id=case_id,
                case_type=str(data.get("case_type") or type_name),
                case_title=str(data.get("case_title") or case_id),
                case_priority=str(data.get("case_priority") or "P2"),
                case_path=rel,
            ).model_dump())
        except (BizException, OSError):
            # 单条坏数据不影响整体
            continue
    return out


def get_case_detail(workspace_path: str, type_name: str, case_id: str) -> dict:
    """返回单个用例的完整内容（用于编辑器 Yaml 面板）"""
    _validate_type(type_name)
    if not case_id or not case_id.strip():
        raise BizException("case_id 不能为空")

    td = paths.type_dir(workspace_path, type_name)
    if not td.exists():
        raise NotFound(f"测试用例类型目录不存在：{type_name}")

    idx = _read_index(td)
    if case_id not in idx:
        raise NotFound(f"用例 id 未在 _index.yaml 中找到：{case_id}")
    entry = idx[case_id]
    if not isinstance(entry, dict):
        raise BizException(f"_index.yaml 中 {case_id} 项格式错误")
    rel = entry.get("case_path")
    if not isinstance(rel, str) or not rel.strip():
        raise BizException(f"_index.yaml 中 {case_id} 缺少 case_path")
    rel = _validate_rel_path(rel)
    case_file = td / rel
    meta = _read_case_meta(case_file)
    data = meta["data"]
    return TestCaseDetail(
        case_id=case_id,
        case_type=str(data.get("case_type") or type_name),
        case_title=str(data.get("case_title") or case_id),
        case_priority=str(data.get("case_priority") or "P2"),
        raw_yaml=meta["raw"],
    ).model_dump()
