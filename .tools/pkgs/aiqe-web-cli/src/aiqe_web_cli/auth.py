"""采集授权闸门：未经用户授权时，start 不允许启动自动化浏览器。

为什么要有这道闸门：
平台的 Bash 工具在 DONT_ASK 模式下整条放行，AI 可以直接跑
`aiqe-web-cli start` 拉起浏览器采集，用户没有任何拦截点。
平台侧不能弹确认框（会挂死会话），所以闸门落在 CLI 层：
授权文件存在、内容合法且未过期才放行，AI 用 Bash 也绕不过去。

授权文件与 `aiqe-web-record` 共用同一份（格式必须一致）：
- Windows：%LOCALAPPDATA%\aiqe-web-record\authorization.json
- 其他：~/.local/share/aiqe-web-record/authorization.json
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

APP_DIR_NAME = "aiqe-web-record"
AUTH_FILE_NAME = "authorization.json"
SCOPE = "auto_capture"


def _base_dir() -> Path:
    """授权文件所在目录。

    子进程的环境变量可能被清空（平台执行外部命令时会清空 env），
    所以 LOCALAPPDATA -> USERPROFILE -> HOME -> Path.home() 逐级兜底，
    不能直接依赖 Path.home()（env 被清空时会抛异常）。
    """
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
        return base / APP_DIR_NAME
    return base / ".local" / "share" / APP_DIR_NAME


def auth_file_path() -> Path:
    """授权文件完整路径。"""
    return _base_dir() / AUTH_FILE_NAME


def evaluate(payload: dict | None, now: datetime | None = None) -> bool:
    """判定一份授权数据是否有效（纯函数，方便测试注入时间）。

    四个条件缺一不可：可解析成对象、authorized 为 true、
    scope 正确、expires_at 未过期。
    """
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
    """读取授权文件；文件不存在 / 读不了 / 坏了 -> None。"""
    path = auth_file_path()
    try:
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def is_authorized(now: datetime | None = None) -> bool:
    """当前是否处于授权状态。"""
    return evaluate(read_authorization(), now)


def authorization_status(now: datetime | None = None) -> dict:
    """给 CLI 打印用的授权状态。"""
    payload = read_authorization()
    authorized = evaluate(payload, now)
    reason = "authorized" if authorized else "not authorized"
    if not authorized and payload is not None:
        if payload.get("authorized") is not True:
            reason = "revoked"
        elif payload.get("scope") != SCOPE:
            reason = "wrong scope"
        else:
            reason = "expired"
    return {
        "ok": True,
        "authorized": authorized,
        "reason": reason,
        "scope": SCOPE,
        "expiresAt": (payload or {}).get("expires_at", ""),
        "authFile": str(auth_file_path()),
    }
