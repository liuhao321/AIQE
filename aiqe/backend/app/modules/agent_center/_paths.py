"""agent_center 模块的共享路径工具

约定：

    <project.workspace_path>/.aiqe/agents/agent_<时间戳>/

- `.aiqe` 是 AIQE 平台在项目工作空间下的约定目录（与 .aiqe/skills、.aiqe/mcp 同级）
- 每个智能体一个**独立目录**，用来存放该智能体自己的工作空间
- 目录名 = `agent_` + 时间戳，**与智能体名称解耦**
  → 改智能体名不影响目录，改名只是改 DB 里的 name 字段
- 数据库 `agent_configs.workspace_path` 存的是**相对项目工作空间**的路径，
  统一用 `/` 分隔（跨平台一致），如 `.aiqe/agents/agent_20261026214530`
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from app.core.exceptions import BizException

# AIQE 约定目录
AIQE_DIR_NAME = ".aiqe"
AGENTS_DIR_NAME = "agents"

# 智能体工作空间目录名前缀 + 时间格式
AGENT_DIR_PREFIX = "agent_"
AGENT_DIR_TIME_FMT = "%Y%m%d%H%M%S"


def agents_root(workspace_path: str) -> Path:
    """返回 <workspace>/.aiqe/agents（**不创建**）"""
    return Path(workspace_path) / AIQE_DIR_NAME / AGENTS_DIR_NAME


def agent_rel_path(dir_name: str) -> str:
    """目录名 → 相对项目工作空间的路径（统一用 / 分隔）"""
    return f"{AIQE_DIR_NAME}/{AGENTS_DIR_NAME}/{dir_name}"


def new_agent_dir_name(workspace_path: str, now: datetime | None = None) -> str:
    """生成一个新的智能体工作空间目录名：agent_<时间戳>

    同一秒内重复创建 → 追加 -2 / -3 后缀，保证目录名唯一。
    """
    base = AGENT_DIR_PREFIX + (now or datetime.now()).strftime(AGENT_DIR_TIME_FMT)
    root = agents_root(workspace_path)
    name = base
    suffix = 1
    while (root / name).exists():
        suffix += 1
        name = f"{base}-{suffix}"
    return name


def resolve_agent_dir(workspace_path: str, rel_path: str) -> Path:
    """把 workspace_path 里的相对路径解析成绝对目录

    安全约定：解析结果必须落在 `<workspace>/.aiqe/agents/` 之内，
    否则一律拒绝（防止 DB 里的路径被篡改后越权读写目录外的文件）。
    """
    ws = Path(workspace_path)
    rel = (rel_path or "").strip().replace("\\", "/")
    if not rel:
        raise BizException("智能体工作空间路径为空")

    target = (ws / rel).resolve()
    try:
        target.relative_to(agents_root(workspace_path).resolve())
    except ValueError:
        raise BizException("智能体工作空间路径不合法")
    return target
