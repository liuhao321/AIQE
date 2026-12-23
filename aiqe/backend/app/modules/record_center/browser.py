"""本机可见浏览器中的测试录制。仅保存显式选择的站点的动作与接口元数据。"""
import json
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.core.exceptions import BizException, Forbidden
from app.db.session import get_db
from app.modules.environment.router import _resolve_workspace
from app.modules.environment.service import list_environments
from app.modules.project.access import admin
from app.modules.workspace.service import safe_join

router = APIRouter(prefix="/browser-recordings", tags=["browser-recordings"])
DIRECTORY = "AI-信息采集/浏览器录制"
MAX_EVENTS = 400
SCRIPT = """
(() => {
  if (window.top !== window) return;
  function record(event) {
    if (!event.isTrusted) return;
    const e = event.target.closest('button,a,input,textarea,select,[role=button],[role=tab],[data-testid]');
    if (!e || e.type === 'password' || (event.type==='click' && e.matches('textarea,select,input:not([type=submit]):not([type=button])'))) return;
    const kind=event.type==='click'?'点击':(e.tagName==='SELECT'?'选择':e.type==='checkbox'||e.type==='radio'?'勾选':'输入');
    const label=e.getAttribute('data-testid') || e.getAttribute('aria-label') || e.name || e.placeholder ||
       (kind==='点击' && e.tagName==='BUTTON' ? e.innerText : '') || e.tagName;
    const key=['data-testid','aria-label','name','placeholder'].find(k=>e.getAttribute(k));
    window.aiqeAction(kind, label.slice(0,60),key||'').catch(()=>{});
  }
  document.addEventListener('click', record, true);
  document.addEventListener('change', record, true);
})();
"""


def origin(url):
    try:
        u = urlsplit(url)
        if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
            return None
        return (u.scheme, u.hostname, u.port or (443 if u.scheme == "https" else 80))
    except ValueError:
        return None


def api_event(url, method, status):
    # 不保存查询串、主机、Cookie、请求体和响应数据。动态路径段改为占位符。
    if method not in ("GET", "POST", "PATCH", "PUT", "DELETE", "HEAD"):
        return None
    parts = urlsplit(url).path.split("/")[:12]
    path = "/".join(
        s if re.fullmatch(r"[A-Za-z_-][a-zA-Z_\-]{0,28}|v\d{1,2}|", s) else "{id}" for s in parts
    )
    return dict(kind="API", method=method, path=path, status=int(status))


def compact(events):
    lines = []
    for event in events:
        line = (
            f"{event['method']} {event['path']} → {event['status']}"
            if event["kind"] == "API"
            else event["kind"] + " " + event["label"]
        )
        if not lines or lines[-1] != line:
            lines.append(line)
    return "\n".join(lines)


class Start(BaseModel):
    url: str = Field(default="about:blank", max_length=1500)
    apiOrigin: str = Field(default="", max_length=500)
    environment: str = Field(min_length=1, max_length=64)
    title: str = Field(default="页面采集", max_length=90)
    captureType: str = Field(default="ui", pattern="^(ui|api|both)$")
    mode: str = Field(default="local", pattern="^(local|remote)$")
    browser: str = Field(default="chromium", pattern="^(chromium|chrome|msedge)$")
    headless: bool = False
    endpoint: str = Field(default="", max_length=500)
    viewportWidth: int = Field(default=1440, ge=320, le=3840)
    viewportHeight: int = Field(default=900, ge=240, le=2160)


@dataclass
class Capture:
    owner: tuple
    root: str
    title: str
    environment: str
    capture_type: str = "ui"
    id: str = field(default_factory=lambda: uuid4().hex)
    started: int = field(default_factory=lambda: int(time.time() * 1000))
    events: list = field(default_factory=list)
    stop: threading.Event = field(default_factory=threading.Event)
    state: str = "启动中"
    message: str = ""

    def add(self, event):
        if event and not self.stop.is_set() and len(self.events) < MAX_EVENTS:
            self.events.append(dict(event, ms=int(time.time() * 1000) - self.started))
            if len(self.events) >= MAX_EVENTS:
                self.message = "已达 400 条事件上限"
                self.stop.set()

    def view(self):
        return dict(
            id=self.id,
            title=self.title,
            environment=self.environment,
            started=self.started,
            state=self.state,
            events=self.events.copy(),
            message=self.message,
        )

    def save(self):
        folder = safe_join(self.root, DIRECTORY)
        folder.mkdir(exist_ok=True, parents=True)
        target = folder / (self.id + ".json")
        temp = target.with_suffix(".tmp")
        temp.write_text(json.dumps(self.view(), ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(target)

    def run(self, params):
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as pw:
                if params.mode == "remote":
                    if not params.endpoint:
                        raise ValueError("远程浏览器需要填写 CDP 地址")
                    browser = pw.chromium.connect_over_cdp(params.endpoint)
                    context = browser.contexts[0] if browser.contexts else browser.new_context()
                else:
                    launch = {"headless": params.headless}
                    if params.browser in ("chrome", "msedge"):
                        launch["channel"] = params.browser
                    try:
                        browser = pw.chromium.launch(**launch)
                    except Exception:
                        launch.pop("channel", None)
                        browser = pw.chromium.launch(**launch)
                    context = browser.new_context(accept_downloads=False, viewport={"width": params.viewportWidth, "height": params.viewportHeight})
                site = origin(params.url)
                api = origin(params.apiOrigin or params.url)

                def action(source, kind, label, key=''):
                    nonlocal site
                    if site is None and origin(source["frame"].url):
                        site = origin(source["frame"].url)
                    if (
                        self.capture_type in ("ui", "both") and
                        origin(source["frame"].url) != site
                        or kind not in ("点击", "输入", "选择", "勾选")
                        or not isinstance(label, str)
                    ):
                        return
                    label = re.sub(r"\s+", " ", label[:60]).strip()
                    if re.search(r"@|\d{5,}|[a-zA-Z0-9_-]{25,}|password|secret|token|密码", label, re.I):
                        label = "[已省略]"
                    info = dict(kind=kind, label=label)
                    if key in ('data-testid','aria-label','name','placeholder') and label != '[已省略]':
                        info["selector"] = "[" + key + "=" + json.dumps(label,ensure_ascii=False) + "]"
                    self.add(info)

                def response(res):
                    req = res.request
                    if self.capture_type not in ("api", "both") or req.resource_type not in ("xhr", "fetch") or origin(res.url) != api:
                        return
                    try:
                        if origin(req.frame.url) == site:
                            self.add(api_event(res.url, req.method, res.status))
                    except Exception:
                        return  # 后台服务请求没有可归属的页面

                context.expose_binding("aiqeAction", action)
                context.add_init_script(SCRIPT)
                context.on("response", response)
                page = context.new_page()
                self.state = "录制中"
                try:
                    if params.url != "about:blank":
                        page.goto(params.url, wait_until="commit", timeout=20000)
                except Exception as e:
                    self.message = "起始页面打开失败，请在浏览器中重试（" + type(e).__name__ + "）"
                while browser.is_connected() and context.pages and not self.stop.is_set():
                    if int(time.time() * 1000) - self.started > 900000:
                        self.message = "已到 15 分钟上限"
                        break
                    try:
                        context.pages[0].wait_for_timeout(200)
                    except Exception:
                        break
                if browser.is_connected():
                    if params.mode == "remote":
                        browser.disconnect()
                    else:
                        browser.close()
            self.state = "已完成"
        except Exception as e:
            if self.events or self.stop.is_set():
                self.state = "已完成"
                self.message = "浏览器已关闭，已保留收到的事件"
            else:
                self.state = "失败"
                self.message = "请核对站点、桌面会话和 Playwright Chromium 安装情况（" + type(e).__name__ + "）"
        if not self.events and self.state == "已完成":
            self.message = "没有收到符合条件的操作或接口响应，本次未生成文件。"
        if self.events:
            try:
                self.save()
            except (OSError, BizException):
                self.message = "录制写入失败，请检查目录权限"
        with lock:
            active.pop(self.owner, None)
            last[self.owner] = self.view()


lock = threading.Lock()
active = {}
last = {}


@router.post("/start")
def start(projectId: str, body: Start, db: Session = Depends(get_db), user=Depends(get_current_user)):
    if not admin(user):
        raise Forbidden("在平台主机打开浏览器需要超级管理员权限")
    ws = _resolve_workspace(db, projectId)
    if (body.url != "about:blank" and not origin(body.url)) or (body.apiOrigin and not origin(body.apiOrigin)):
        raise BizException("请填写有效的 HTTP 或 HTTPS 站点")
    if not any(e["key"] == body.environment and e["enabled"] for e in list_environments(ws)):
        raise BizException("请选择可用环境")
    rec = Capture((projectId, user["id"]), ws, body.title, body.environment, body.captureType)
    with lock:
        if any(k[1] == user["id"] for k in active):
            raise BizException("该账号已有录制任务，请先停止")
        active[rec.owner] = rec
        threading.Thread(target=rec.run, args=(body,), daemon=True).start()
    return ok(rec.view())


@router.post("/stop")
def stop(projectId: str, user=Depends(get_current_user)):
    with lock:
        rec = active.get((projectId, user["id"]))
        if rec:
            rec.stop.set()
    return ok()


@router.get("")
def records(projectId: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    ws = _resolve_workspace(db, projectId)
    key = (projectId, user["id"])
    with lock:
        running = active.get(key)
        if running:
            return ok({"current": running.view(), "items": []})
        recent = last.get(key)
    folder = safe_join(ws, DIRECTORY) if Path(ws).is_dir() else None
    items = []
    if folder and folder.is_dir():
        for f in sorted(folder.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)[:30]:
            if f.is_symlink() or not re.fullmatch("[a-f0-9]{32}", f.stem) or f.stat().st_size > 500000:
                continue
            try:
                item = json.loads(f.read_text(encoding="utf-8"))
                if item["id"] != f.stem or len(item["events"]) > MAX_EVENTS:
                    continue
                item["summary"] = compact(item["events"])
                items.append(item)
            except (KeyError, TypeError, OSError, ValueError):
                continue
    return ok({"current": recent, "items": items})
