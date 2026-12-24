"""Project-scoped access to aiqe-web-record's paired PNG and ARIA snapshots."""
import base64
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.common.response import ok
from app.core.deps import get_current_user
from app.core.exceptions import BizException, Forbidden, NotFound
from app.db.session import get_db
from app.modules.environment.router import _resolve_workspace
from app.modules.project.access import admin, authorize
from app.modules.workspace.service import safe_join
from .browser import origin

router = APIRouter(prefix="/page-snapshots", tags=["page-snapshots"])
_lock = threading.Lock()
_launch = None


class Target(BaseModel):
    url: str = Field(min_length=1, max_length=2048)


def directory(projectId: str, db=Depends(get_db), user=Depends(get_current_user)):
    authorize(db, user, projectId)
    ws = _resolve_workspace(db, projectId)
    folder = safe_join(ws, "AI-信息采集")
    if folder != Path(ws).resolve() / "AI-信息采集":
        raise BizException("采集目录不能使用链接")
    return folder


def session():
    try:
        from aiqe_web_record.cli import _running_session
    except ImportError:
        return None
    return _running_session()


def state(folder):
    info = session()
    if info and info.get("batchDir") and Path(info["batchDir"]).resolve() == folder:
        return "启动中" if info.get("status") == "starting" else "采集中"
    if _launch and _launch[0] == folder:
        code = _launch[1].poll()
        if code is None:
            return "启动中"
        if code:
            return "启动失败，请检查 aiqe-web-record 和 Chromium 安装及桌面会话"
    return ""


@router.post("/start")
def start(body: Target, folder=Depends(directory), user=Depends(get_current_user)):
    global _launch
    if not admin(user):
        raise Forbidden("仅超级管理员可在平台主机启动采集")
    url = body.url.strip()
    if not origin(url) or re.search(r"[\s\\]", url):
        raise BizException("请填写有效的 HTTP 或 HTTPS 页面地址")
    with _lock:
        if (_launch and _launch[1].poll() is None) or session():
            raise BizException("已有 SNAP 浏览器运行中，请在悬浮窗结束录制后再启动")
        try:
            proc = subprocess.Popen(
                [sys.executable, "-I", "-X", "utf8", "-m", "aiqe_web_record", "record", url, "-o", str(folder.parent)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                start_new_session=os.name != "nt",
            )
        except OSError as exc:
            raise BizException("无法启动 SNAP 采集进程") from exc
        _launch = (folder, proc)
    return ok()


@router.post("/stop")
def stop(folder=Depends(directory), user=Depends(get_current_user)):
    """Stop the SNAP browser started for this project."""
    global _launch
    if not admin(user):
        raise Forbidden("仅超级管理员可停止平台主机采集")
    with _lock:
        if not _launch or _launch[0] != folder:
            if session():
                raise BizException("当前 SNAP 采集由其他会话启动，请在悬浮窗中结束")
            raise BizException("当前没有正在进行的 SNAP 采集")
        proc = _launch[1]
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
        _launch = None
    return ok(message="SNAP 采集已停止")


def pair(folder, key):
    # Ignore paths supplied inside the JSON. Only read a matching, numbered pair.
    if not re.fullmatch(r"(?:[^/\\:\x00]+/){2,}json/dom_[0-9]+\.json", key):
        raise ValueError
    if any(part in (".", "..") or part.endswith((" ", ".")) for part in key.split("/")):
        raise ValueError
    doc = folder / key
    image = doc.parent.parent / "img" / ("screenshot_" + doc.stem[4:] + ".png")
    if any(p.resolve() != p or not p.is_file() for p in (doc, image)):
        raise ValueError
    if doc.stat().st_size > 8 * 1024 * 1024:
        raise ValueError
    data = json.loads(doc.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("content"), str):
        raise ValueError
    return data, image


@router.get("")
def snapshots(folder=Depends(directory)):
    items = []
    for path in folder.rglob("dom_*.json"):
        key = path.relative_to(folder).as_posix()
        try:
            data, _ = pair(folder, key)
            items.append(dict(key=key, module=data.get("module") or path.parents[2].name,
                              func=data.get("func") or path.parents[1].name,
                              started=int(path.stat().st_mtime * 1000)))
        except (ValueError, OSError, RuntimeError):
            continue  # The recorder may still be writing this file.
    return ok(dict(items=sorted(items, key=lambda x: x["started"], reverse=True), state=state(folder)))


@router.get("/detail")
def detail(key: str, folder=Depends(directory)):
    try:
        data, image = pair(folder, key)
        if image.stat().st_size > 24 * 1024 * 1024:
            raise BizException("截图超过 24 MB，请在项目文件中查看")
        png = image.read_bytes()
        if not png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError
    except (ValueError, OSError, RuntimeError) as exc:
        raise NotFound("采集文件不存在或格式异常") from exc
    return ok(dict(content=data["content"], desc=data.get("desc"), url=data.get("url"),
                   image="data:image/png;base64," + base64.b64encode(png).decode("ascii")))
