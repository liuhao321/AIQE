"""environment 模块业务逻辑"""
from __future__ import annotations

import re
import shutil
import time
from pathlib import Path
from typing import Optional

import yaml

from app.core.exceptions import BizException, Conflict, NotFound
from app.modules._env_paths import env_dir, list_env_keys, meta_path
from app.modules.environment.schemas import EnvironmentOut
from app.modules.env_var import service as env_var_service

DEFAULT_ENV_KEY = "default"
DEFAULT_ENV_NAME = "默认"
DEFAULT_ENV_DESC = "系统自动创建的默认环境"
_ENV_KEY_RE = re.compile(r"^[A-Za-z]+$")


# ---------- YAML I/O ----------
def _now_ms() -> int:
    return int(time.time() * 1000)


def _read_yaml(path: Path, default: dict | None = None) -> dict:
    if not path.exists():
        return default if default is not None else {}
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data if isinstance(data, dict) else (default if default is not None else {})


def _write_yaml_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        yaml.safe_dump(
            data, f, allow_unicode=True,
            sort_keys=False, default_flow_style=False,
        )
    tmp.replace(path)


def _write_meta(workspace_path: str, env_key: str, meta: dict) -> None:
    _write_yaml_atomic(meta_path(workspace_path, env_key), meta)


def validate_env_key(env_key: str) -> None:
    if not _ENV_KEY_RE.fullmatch(env_key):
        raise BizException("环境 Key 仅允许英文字母")


def _is_default(meta: dict) -> bool:
    return bool(meta.get("is_default", False))


def _ensure_default_env(workspace_path: str) -> None:
    keys = list_env_keys(workspace_path)
    if keys:
        for k in keys:
            m = _read_yaml(meta_path(workspace_path, k))
            if _is_default(m):
                return
    _create_default_meta(workspace_path)


def _create_default_meta(workspace_path: str) -> None:
    meta = {
        "name": DEFAULT_ENV_NAME,
        "description": DEFAULT_ENV_DESC,
        "enabled": True,
        "is_default": True,
        "updated_at": _now_ms(),
    }
    env_dir(workspace_path, DEFAULT_ENV_KEY)
    _write_meta(workspace_path, DEFAULT_ENV_KEY, meta)
    env_var_service.ensure_env_var_file(workspace_path, DEFAULT_ENV_KEY)


# ---------- 公开 service ----------
def list_environments(workspace_path: str) -> list[dict]:
    _ensure_default_env(workspace_path)
    items: list[dict] = []
    for k in list_env_keys(workspace_path):
        meta = _read_yaml(meta_path(workspace_path, k))
        var_count = env_var_service.count_vars(workspace_path, k)
        items.append(EnvironmentOut.from_meta(k, meta, var_count).model_dump())
    return items


def get_environment(workspace_path: str, env_key: str) -> dict:
    _ensure_default_env(workspace_path)
    meta = _read_yaml(meta_path(workspace_path, env_key), default=None)
    if meta is None:
        raise NotFound(f"环境 '{env_key}' 不存在")
    var_count = env_var_service.count_vars(workspace_path, env_key)
    return EnvironmentOut.from_meta(env_key, meta, var_count).model_dump()


def create_environment(workspace_path: str, key: str, name: str, description: str) -> dict:
    _ensure_default_env(workspace_path)
    validate_env_key(key)
    if key == DEFAULT_ENV_KEY:
        raise Conflict("'default' 是保留名称，请使用其他英文 Key")

    existing = list_env_keys(workspace_path)
    if key in existing:
        raise Conflict(f"环境 '{key}' 已存在")

    meta = {
        "name": name,
        "description": description or "",
        "enabled": True,
        "is_default": False,
        "updated_at": _now_ms(),
    }
    env_dir(workspace_path, key)
    _write_meta(workspace_path, key, meta)

    # 新建环境：env_var.yaml 不预填任何数据（用户要求"完全空，不跨环境同步"）
    # 后续用户手动"新增变量"时再写
    return get_environment(workspace_path, key)


def update_environment(
    workspace_path: str,
    env_key: str,
    name: Optional[str] = None,
    description: Optional[str] = None,
    enabled: Optional[bool] = None,
) -> dict:
    _ensure_default_env(workspace_path)
    meta = _read_yaml(meta_path(workspace_path, env_key), default=None)
    if meta is None:
        raise NotFound(f"环境 '{env_key}' 不存在")

    is_default = _is_default(meta)
    if name is not None:
        meta["name"] = name
    if description is not None:
        meta["description"] = description
    if enabled is not None:
        if is_default and enabled is False:
            raise BizException("默认环境不能被禁用")
        meta["enabled"] = bool(enabled)

    meta["updated_at"] = _now_ms()
    _write_meta(workspace_path, env_key, meta)
    return get_environment(workspace_path, env_key)


def delete_environment(workspace_path: str, env_key: str) -> None:
    _ensure_default_env(workspace_path)
    meta = _read_yaml(meta_path(workspace_path, env_key), default=None)
    if meta is None:
        raise NotFound(f"环境 '{env_key}' 不存在")
    if _is_default(meta):
        raise BizException("默认环境不能被删除")
    shutil.rmtree(env_dir(workspace_path, env_key), ignore_errors=True)


def set_default_environment(workspace_path: str, env_key: str) -> dict:
    _ensure_default_env(workspace_path)
    target_meta = _read_yaml(meta_path(workspace_path, env_key), default=None)
    if target_meta is None:
        raise NotFound(f"环境 '{env_key}' 不存在")

    now = _now_ms()
    for k in list_env_keys(workspace_path):
        if k == env_key:
            continue
        m = _read_yaml(meta_path(workspace_path, k))
        if m.get("is_default"):
            m["is_default"] = False
            m["updated_at"] = now
            _write_meta(workspace_path, k, m)

    target_meta["enabled"] = True
    target_meta["is_default"] = True
    target_meta["updated_at"] = now
    _write_meta(workspace_path, env_key, target_meta)
    return get_environment(workspace_path, env_key)


def toggle_environment(workspace_path: str, env_key: str) -> dict:
    _ensure_default_env(workspace_path)
    meta = _read_yaml(meta_path(workspace_path, env_key), default=None)
    if meta is None:
        raise NotFound(f"环境 '{env_key}' 不存在")

    is_default = _is_default(meta)
    new_val = not bool(meta.get("enabled", True))
    if is_default and new_val is False:
        raise BizException("默认环境不能被禁用")

    meta["enabled"] = new_val
    meta["updated_at"] = _now_ms()
    _write_meta(workspace_path, env_key, meta)
    return get_environment(workspace_path, env_key)
