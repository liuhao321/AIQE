"""env_var 模块业务逻辑

跨环境同步不变量（与笔记需求一致）：
- 同一项目下所有环境的"变量 Key 集合"一致；只有"值"不同。
- 新建环境：把其他环境已有的 Key 拷到新环境（值空）。
- 新增变量：在所有环境都加上该 Key；值在当前环境 = 入参，其他 = 空。
- 删除变量：在所有环境都移除该 Key。
"""
from __future__ import annotations

from typing import Optional

import yaml

from app.core.exceptions import BizException, Conflict, NotFound
from app.modules._env_paths import env_var_path, list_env_keys
from app.modules.environment import service as env_service
from app.modules.env_var.schemas import EnvVarOut


def _read_env_vars(workspace_path: str, env_key: str) -> dict:
    path = env_var_path(workspace_path, env_key)
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise BizException("变量文件格式错误，请在工作空间检查原文件")
    return data


def _normalize_key(key: str) -> str:
    """变量 Key 不区分大小写：统一存为大写"""
    return (key or "").strip().upper()


def _find_real_key(data: dict, key: str) -> str | None:
    """在 data 里大小写不敏感地查找 key，返回实际存储的 key；找不到返回 None"""
    target = key.upper()
    for k in data.keys():
        if str(k).upper() == target:
            return k
    return None


def _write_env_vars(workspace_path: str, env_key: str, data: dict) -> None:
    path = env_var_path(workspace_path, env_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        yaml.safe_dump(
            data, f, allow_unicode=True, sort_keys=False, default_flow_style=False,
        )
    tmp.replace(path)


def ensure_env_var_file(workspace_path: str, env_key: str) -> None:
    path = env_var_path(workspace_path, env_key)
    if not path.exists():
        _write_env_vars(workspace_path, env_key, {})


def count_vars(workspace_path: str, env_key: str) -> int:
    return len(_read_env_vars(workspace_path, env_key))


def get_all_known_vars_across_envs(workspace_path: str, exclude: str | None = None) -> list[str]:
    keys: set[str] = set()
    for k in list_env_keys(workspace_path):
        if k == exclude:
            continue
        for vk in _read_env_vars(workspace_path, k).keys():
            keys.add(str(vk))
    return sorted(keys)


def _ensure_known_env(workspace_path: str, env_key: str) -> None:
    if env_key not in list_env_keys(workspace_path):
        raise NotFound(f"环境 '{env_key}' 不存在")


def list_env_vars(workspace_path: str, env_key: str) -> list[dict]:
    env_service._ensure_default_env(workspace_path)  # noqa: SLF001
    _ensure_known_env(workspace_path, env_key)
    data = _read_env_vars(workspace_path, env_key)
    return [EnvVarOut.from_var(k, v).model_dump() for k, v in data.items()]


def create_env_var(workspace_path: str, env_key: str, key: str, description: str, value: str) -> list[dict]:
    env_service._ensure_default_env(workspace_path)  # noqa: SLF001
    _ensure_known_env(workspace_path, env_key)

    # 统一大写 + 大小写不敏感的去重
    key = _normalize_key(key)
    if not key:
        raise BizException("变量 Key 不能为空")

    data = _read_env_vars(workspace_path, env_key)
    if _find_real_key(data, key) is not None:
        raise Conflict(f"变量 '{key}' 已存在")
    data[key] = {"description": description or "", "value": value or ""}
    _write_env_vars(workspace_path, env_key, data)

    for other in list_env_keys(workspace_path):
        if other == env_key:
            continue
        other_data = _read_env_vars(workspace_path, other)
        real = _find_real_key(other_data, key)
        if real is not None:
            if isinstance(other_data[real], dict):
                other_data[real]["description"] = description or ""
                _write_env_vars(workspace_path, other, other_data)
            continue
        other_data[key] = {"description": description or "", "value": ""}
        _write_env_vars(workspace_path, other, other_data)

    return list_env_vars(workspace_path, env_key)


def update_env_var(
    workspace_path: str, env_key: str, key: str,
    description: Optional[str] = None, value: Optional[str] = None,
) -> list[dict]:
    env_service._ensure_default_env(workspace_path)  # noqa: SLF001
    _ensure_known_env(workspace_path, env_key)

    target = _normalize_key(key)
    data = _read_env_vars(workspace_path, env_key)
    real = _find_real_key(data, key)
    if real is None:
        raise NotFound(f"变量 '{target}' 不存在")

    if not isinstance(data[real], dict):
        data[real] = {"description": "", "value": str(data[real] or "")}

    if description is not None:
        data[real]["description"] = description
        for other in list_env_keys(workspace_path):
            if other == env_key:
                continue
            other_data = _read_env_vars(workspace_path, other)
            other_real = _find_real_key(other_data, key)
            if other_real is not None and isinstance(other_data[other_real], dict):
                other_data[other_real]["description"] = description
                _write_env_vars(workspace_path, other, other_data)
    if value is not None:
        data[real]["value"] = value

    _write_env_vars(workspace_path, env_key, data)
    return list_env_vars(workspace_path, env_key)


def delete_env_var(workspace_path: str, env_key: str, key: str) -> list[dict]:
    env_service._ensure_default_env(workspace_path)  # noqa: SLF001
    _ensure_known_env(workspace_path, env_key)

    target = _normalize_key(key)
    for k in list_env_keys(workspace_path):
        data = _read_env_vars(workspace_path, k)
        real = _find_real_key(data, key)
        if real is not None:
            del data[real]
            _write_env_vars(workspace_path, k, data)
    return list_env_vars(workspace_path, env_key)


def reload_env_vars(workspace_path: str, env_key: str) -> list[dict]:
    env_service._ensure_default_env(workspace_path)  # noqa: SLF001
    _ensure_known_env(workspace_path, env_key)
    return list_env_vars(workspace_path, env_key)


def init_env_vars_from_others(workspace_path: str, target_key: str) -> None:
    ensure_env_var_file(workspace_path, target_key)
    target_data = _read_env_vars(workspace_path, target_key)
    if target_data:
        return
    for k in get_all_known_vars_across_envs(workspace_path, exclude=target_key):
        target_data[k] = {"description": "", "value": ""}
    _write_env_vars(workspace_path, target_key, target_data)


def bulk_create_env_vars(workspace_path: str, env_key: str, items: list[dict]) -> list[dict]:
    env_service._ensure_default_env(workspace_path)  # noqa: SLF001
    _ensure_known_env(workspace_path, env_key)

    if not items:
        raise BizException("批量新增内容不能为空")

    # 先做大小写归一化 + 内部去重
    normalized_items: list[dict] = []
    seen: set[str] = set()
    for it in items:
        k = _normalize_key(it.get("key", ""))
        desc = it.get("description", "") or ""
        val = it.get("value", "") or ""
        if not k:
            raise BizException("存在空 Key，已停止批量新增")
        if k in seen:
            raise Conflict(f"变量 '{k}' 在本次批量中重复")
        seen.add(k)
        normalized_items.append({"key": k, "description": desc, "value": val})

    cur = _read_env_vars(workspace_path, env_key)
    for it in normalized_items:
        if _find_real_key(cur, it["key"]) is not None:
            raise Conflict(f"变量 '{it['key']}' 已存在")

    for it in normalized_items:
        k = it["key"]
        desc = it["description"]
        val = it["value"]
        cur[k] = {"description": desc, "value": val}
        _write_env_vars(workspace_path, env_key, cur)
        for other in list_env_keys(workspace_path):
            if other == env_key:
                continue
            o = _read_env_vars(workspace_path, other)
            real = _find_real_key(o, k)
            if real is None:
                o[k] = {"description": desc, "value": ""}
                _write_env_vars(workspace_path, other, o)
            else:
                if isinstance(o[real], dict):
                    o[real]["description"] = desc
                    _write_env_vars(workspace_path, other, o)
    return list_env_vars(workspace_path, env_key)
