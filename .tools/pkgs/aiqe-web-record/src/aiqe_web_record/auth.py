"""采集授权：用户在 SNAP 面板上手动点「授权 AI 采集」后，外部命令才允许采集。

为什么必须有这道闸门：
平台的 Bash 工具在 DONT_ASK 模式下是**整条放行**的（见 aiqe/backend/app/modules/chat/service.py），
AI 可以直接跑 `aiqe-web-record snapshot` / `aiqe-web-cli start`，
用户没有任何拦截点 —— 表现为「AI 在自动采集，我不知情」。
平台没有确认 UI（弹确认会让会话挂死），所以闸门落在 CLI 层：
授权文件存在且未过期才放行，AI 用 Bash 也绕不过去。

授权文件与 `aiqe-web-cli` 共用同一份（格式必须一致）：
- Windows：%LOCALAPPDATA%\aiqe-web-record\authorization.json
- 其他：~/.local/share/aiqe-web-record/authorization.json
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from pathlib import Path

APP_DIR_NAME = "aiqe-web-record"
AUTH_FILE_NAME = "authorization.json"
SCOPE = "auto_capture"
DEFAULT_TTL_MINUTES = 60


def _base_dir() -> Path:
    """授权文件所在目录。

    子进程的环境变量可能被清空（平台执行外部命令时会清空 env），
    所以 LOCALAPPDATA → USERPROFILE → HOME → cwd 逐级兜底，
    不能直接用 Path.home()（在 env 被清空时会抛异常）。
    """
    local = os.environ.get("LOCALAPPDATA") or os.environ.get("USERPROFILE")
    if local:
        base = Path(local)
    else:
        home = os.environ.get("HOME")
        base = Path(home) if home else Path.cwd()
    if os.name == "nt":
        return base / APP_DIR_NAME
    return base / ".local" / "share" / APP_DIR_NAME


def auth_file_path() -> Path:
    """授权文件完整路径"""
    return _base_dir() / AUTH_FILE_NAME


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
    """读取授权文件；读不到 / 坏了 → None"""
    path = auth_file_path()
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def is_authorized(now: datetime | None = None) -> bool:
    """当前是否处于授权状态"""
    return evaluate(read_authorization(), now)


def grant(ttl_minutes: int = DEFAULT_TTL_MINUTES, now: datetime | None = None) -> dict:
    """写入授权（用户在面板上点「授权 AI 采集」时调用）"""
    moment = now or datetime.now()
    payload = {
        "authorized": True,
        "scope": SCOPE,
        "granted_at": moment.isoformat(timespec="seconds"),
        "expires_at": (moment + timedelta(minutes=max(1, int(ttl_minutes)))).isoformat(
            timespec="seconds"
        ),
    }
    path = auth_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def revoke() -> None:
    """撤销授权（用户点「取消授权」时调用）"""
    path = auth_file_path()
    try:
        if path.is_file():
            path.unlink()
    except OSError:
        pass


def status(now: datetime | None = None) -> dict:
    """给面板 / CLI 看的授权状态"""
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
