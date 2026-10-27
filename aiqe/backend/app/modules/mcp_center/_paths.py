"""mcp_center 模块的共享路径工具

约定：
<project.workspace_path>/.aiqe/mcp/<mcp-name>.json

- `.aiqe` 是 AIQE 平台在项目工作空间下的约定目录
- 每个 MCP 一个 JSON 配置文件，文件名 = MCP 名称 + `.json`
- MCP 名称即文件名 → 必须做合法性校验（禁止 . / .. / 路径分隔符 / Windows 保留字符）
"""
from __future__ import annotations

import re
from pathlib import Path

# AIQE 约定目录
AIQE_DIR_NAME = ".aiqe"
MCP_DIR_NAME = "mcp"

# 配置文件扩展名
MCP_FILE_EXT = ".json"

# MCP 名称（= 文件名去扩展名）最大长度
NAME_MAX_LEN = 100

# Windows 保留字符 + 控制字符（禁止出现在文件名里）
_NAME_FORBIDDEN_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def mcp_root(workspace_path: str) -> Path:
    """返回 <workspace>/.aiqe/mcp（不存在则创建）"""
    p = Path(workspace_path) / AIQE_DIR_NAME / MCP_DIR_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


def mcp_root_path(workspace_path: str) -> Path:
    """返回 <workspace>/.aiqe/mcp（**不创建**，仅用于展示路径 / 只读列举）"""
    return Path(workspace_path) / AIQE_DIR_NAME / MCP_DIR_NAME


def mcp_file(workspace_path: str, name: str) -> Path:
    """返回某个 MCP 的配置文件路径（不创建）"""
    return mcp_root_path(workspace_path) / f"{name}{MCP_FILE_EXT}"


def list_mcp_files(workspace_path: str) -> list[Path]:
    """列出 .aiqe/mcp 下所有 MCP 配置文件（只取 .json，按名称排序）

    目录不存在 → 返回空列表（列表接口不应该顺手在磁盘上建目录）。
    """
    root = mcp_root_path(workspace_path)
    try:
        items = [
            p for p in root.iterdir()
            if p.is_file() and p.suffix.lower() == MCP_FILE_EXT
        ]
    except OSError:
        return []
    items.sort(key=lambda p: p.stem.lower())
    return items


def is_valid_name(name: str) -> bool:
    """MCP 名称（= 文件名）是否合法"""
    if not name or not name.strip():
        return False
    if len(name) > NAME_MAX_LEN:
        return False
    if name in (".", ".."):
        return False
    if name.strip() != name:          # 不允许首尾空白
        return False
    if _NAME_FORBIDDEN_RE.search(name):
        return False
    return True


def normalize_name(raw: str) -> str:
    """把用户输入的名称规整成合法文件名（去 .json 后缀 / 去空白）"""
    name = (raw or "").strip()
    if name.lower().endswith(MCP_FILE_EXT):
        name = name[: -len(MCP_FILE_EXT)].strip()
    return name
