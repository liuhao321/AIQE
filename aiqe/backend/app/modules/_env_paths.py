"""environment / env_var 模块共享的文件系统路径工具

约定：
<project.workspace_path>/AI-环境变量/<env_key>/
  ├── meta.yaml     # {name, description, enabled, is_default, updated_at}
  └── env_var.yaml  # {<varKey>: {description, value}}
"""
from pathlib import Path

# 来自 Part3 workspace/presets.py 的"AI-环境变量"——保持与 Part3 工作空间预置一致
ENV_VARS_DIR = "AI-环境变量"
META_FILE = "meta.yaml"
ENV_VAR_FILE = "env_var.yaml"


def env_root(workspace_path: str) -> Path:
    p = Path(workspace_path) / ENV_VARS_DIR
    p.mkdir(parents=True, exist_ok=True)
    return p


def env_dir(workspace_path: str, env_key: str) -> Path:
    p = env_root(workspace_path) / env_key
    p.mkdir(parents=True, exist_ok=True)
    return p


def meta_path(workspace_path: str, env_key: str) -> Path:
    return env_dir(workspace_path, env_key) / META_FILE


def env_var_path(workspace_path: str, env_key: str) -> Path:
    return env_dir(workspace_path, env_key) / ENV_VAR_FILE


def list_env_keys(workspace_path: str) -> list[str]:
    root = env_root(workspace_path)
    return sorted(p.name for p in root.iterdir() if p.is_dir())
