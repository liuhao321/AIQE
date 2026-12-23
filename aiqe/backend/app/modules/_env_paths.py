"""environment / env_var 模块共享的文件系统路径工具

约定：
<project.workspace_path>/AI-环境变量/<env_key>/
  ├── meta.yaml     # {name, description, enabled, is_default, updated_at}
  └── env_var.yaml  # {<varKey>: {description, value}}
"""
from pathlib import Path

from app.core.exceptions import BizException

# 来自 workspace/presets.py 的"AI-环境变量"——保持与 AIQE 工作空间预置一致
ENV_VARS_DIR = "AI-环境变量"
META_FILE = "meta.yaml"
ENV_VAR_FILE = "env_var.yaml"


def _child(parent: Path, name: str) -> Path:
    path = parent / name
    if not name or name in (".", "..") or any(c in name for c in "/\\:") or path.resolve() != path:
        raise BizException("环境目录或变量文件必须位于当前项目内")
    return path


def env_root(workspace_path: str) -> Path:
    p = _child(Path(workspace_path).resolve(), ENV_VARS_DIR)
    p.mkdir(parents=True, exist_ok=True)
    return p


def env_dir(workspace_path: str, env_key: str) -> Path:
    p = _child(env_root(workspace_path), env_key)
    p.mkdir(parents=True, exist_ok=True)
    return p


def meta_path(workspace_path: str, env_key: str) -> Path:
    return _child(env_dir(workspace_path, env_key), META_FILE)


def env_var_path(workspace_path: str, env_key: str) -> Path:
    return _child(env_dir(workspace_path, env_key), ENV_VAR_FILE)


def list_env_keys(workspace_path: str) -> list[str]:
    root = env_root(workspace_path)
    return sorted(p.name for p in root.iterdir() if p.is_dir())
