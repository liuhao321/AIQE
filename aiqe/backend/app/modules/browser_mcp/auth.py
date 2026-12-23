"""采集授权闸门（平台侧）。

判定逻辑与外部工具包 `aiqe-web-record` / `aiqe-web-cli` 的 auth.py **必须一致**：
两边读同一份文件、同一套字段。改一处就要同步另一处。

授权文件：
- Windows：%LOCALAPPDATA%\aiqe-web-record\authorization.json
- 其他：~/.local/share/aiqe-web-record/authorization.json

内容：{"authorized": true, "scope": "auto_capture", "granted_at": ..., "expires_at": ...}

授权的语义：**AI 自动驱动浏览器采集**需要用户点头；
用户在 SNAP 面板上自己输入、自己点 SNAP 的**手动采集不需要授权**。
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

APP_DIR_NAME = "aiqe-web-record"
AUTH_FILE_NAME = "authorization.json"
SCOPE = "auto_capture"

NOT_AUTHORIZED_MESSAGE = (
    "未授权自动采集：请在浏览器的 SNAP 面板上点「授权 AI 采集」后重试"
)


def auth_file_path() -> Path:
    """授权文件路径（子进程 env 可能被清空，逐级兜底）"""
    local = os.environ.get("LOCALAPPDATA") or os.environ.get("USERPROFILE")
    if local:
        base = Path(local)
    else:
        home = os.environ.get("HOME")
        if home:
            base = Path(home)
        else:
            try:
                base = Path.home()
            except (RuntimeError, OSError):
                base = Path.cwd()
    if os.name == "nt":
        return base / APP_DIR_NAME / AUTH_FILE_NAME
    return base / ".local" / "share" / APP_DIR_NAME / AUTH_FILE_NAME


def evaluate(payload: dict | None, now: datetime | None = None) -> bool:
    """判定一份授权数据是否有效（纯函数，方便测试注入时间）"""
    if not isinstance(payload, dict):
        return False
    if payload.get("authorized") is not True:
        return False
    if payload.get("scope") != SCOPE:
        return False
    expires = payload.get("expires_at")
    if not isinstance(expires, str) or not expires:
        return False
    try:
        deadline = datetime.fromisoformat(expires)
    except ValueError:
        return False
    return (now or datetime.now()) < deadline


def read_authorization() -> dict | None:
    """读取授权文件；读不到 / 坏了 -> None"""
    path = auth_file_path()
    try:
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def is_authorized(now: datetime | None = None) -> bool:
    """当前是否处于授权状态"""
    return evaluate(read_authorization(), now)


def require_authorization() -> None:
    """未授权就抛错（调用方把它变成一句用户能懂的话）"""
    if not is_authorized():
        raise PermissionError(NOT_AUTHORIZED_MESSAGE)
