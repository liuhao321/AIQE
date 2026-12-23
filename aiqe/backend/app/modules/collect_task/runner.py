"""采集执行器：把一组 URL 采成「截图 + DOM 快照」

流程：

1. **授权闸门**：AI 自动采集必须有用户在 SNAP 面板点过「授权 AI 采集」
   （未授权 → 任务直接失败，把授权提示带回去，不要自己去绕）。
2. 起后台浏览器（aiqe-web-cli，CDP 9222）—— 复用固定 user_data 的登录态。
3. Playwright 连 CDP，逐个 URL：截图 + aria 快照 →
   落 <工作空间>/AI-信息采集/<模块>/<功能点>/{img,json}/<NNN>.{png,json}。
4. 产物同步到 MinIO（对象存储，便于分发 / 下载）。
5. 关浏览器（无论成功失败都关）。

**为什么用 web-cli 而不是自己 launch**：web-cli 用 persistent context，
登录态存在固定 user_data 目录里，
而且它有授权闸门与端口状态管理，平台不重复造。
"""
from __future__ import annotations

import json
import logging
import re
import socket
import subprocess
import time
from pathlib import Path

from app.common import infra
from app.config import settings
from app.core.exceptions import BizException
from app.db.session import SessionLocal
from app.modules.browser_mcp import auth as capture_auth
from app.modules.collect_task import service as task_service

logger = logging.getLogger("app.collect_task.runner")

CDP_PORT = 9222
CDP_URL = f"http://127.0.0.1:{CDP_PORT}"
PAGE_WAIT_MS = 1800

# 浏览器互斥锁：web-cli 的 CDP 端口是**全局唯一**的 9222，
# 两个采集同时跑必然抢同一个浏览器（表现为「浏览器被占用 / 页面串了」）。
# 用 Redis 分布式锁而不是进程内锁：API 进程和独立 worker 进程都要受约束。
BROWSER_LOCK_KEY = "web-browser:9222"
BROWSER_LOCK_TTL = 1800
MAX_QUEUE_RETRIES = 30          # 排队重试上限（每次间隔 3 秒 → 最多等 90 秒）


def _web_cli_cmd() -> str:
    """web-cli 命令名（走 tool_cli 解析，不写死）"""
    from app.common import tool_cli

    return tool_cli.web_cli_cmd()


def _port_open(port: int, timeout: float = 0.3) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _wait_port(port: int, seconds: float = 30.0) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if _port_open(port):
            return True
        time.sleep(0.5)
    return False


def _safe(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", (name or "").strip())
    return cleaned[:60].strip("_") or "未命名"


def _safe_name(name: str) -> str:
    """洗成合法的 Windows 目录名（非法字符会直接让 mkdir 报 WinError 123）"""
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", (name or "").strip())
    return cleaned[:60].strip("_") or "未命名"


def _func_name(url: str, title: str) -> str:
    """功能点名：优先取 URL 末段，取不到就用页面标题"""
    path = url.split("?", 1)[0].rstrip("/")
    tail = path.rsplit("/", 1)[-1] if "/" in path else ""
    tail = _safe(tail)
    if tail and not tail.lower().endswith((".html", ".htm")):
        return tail
    return _safe(title) or "页面"


def _next_seq(target_dir: Path) -> int:
    img_dir = target_dir / "img"
    if not img_dir.is_dir():
        return 1
    max_n = 0
    for p in img_dir.glob("screenshot_*.png"):
        suffix = p.stem[len("screenshot_"):]
        if suffix.isdigit():
            max_n = max(max_n, int(suffix))
    return max_n + 1


def _start_browser(workspace: Path) -> bool:
    """起后台浏览器（已有一个就直接复用）"""
    if _port_open(CDP_PORT):
        return True
    cmd = [_web_cli_cmd(), "start"]
    try:
        subprocess.Popen(
            cmd,
            cwd=str(workspace),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("[collect_task] 启动浏览器失败：%s", exc)
        return False
    return _wait_port(CDP_PORT, 40)


def _stop_browser(workspace: Path) -> None:
    try:
        subprocess.run(
            [_web_cli_cmd(), "close"],
            cwd=str(workspace),
            capture_output=True,
            timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:  # noqa: BLE001
        pass


def _resolve_workspace(db, project_id: str) -> Path:
    """项目工作空间目录（以项目表里的配置为准）"""
    from app.modules.project import service as project_service

    project = project_service.get_project(db, project_id)
    path = str((project or {}).get("workspace_path") or "").strip()
    if not path:
        raise BizException("项目未配置工作空间路径")
    return Path(path)


def _requeue_when_busy(db, task_id: str, task: dict) -> dict:
    """浏览器被别人占着 → 放回队列稍后再试（排队是正常的，不是失败）"""
    from app.modules.collect_task import queue as task_queue

    retries = int((task.get("result") or {}).get("retries") or 0) + 1
    if retries > MAX_QUEUE_RETRIES:
        task_service.update_task(
            db, task_id,
            status=task_service.STATUS_FAILED,
            message="浏览器长时间被占用，任务已放弃（请稍后重试）",
            result_json={"retries": retries},
        )
        return {"ok": False, "error": "browser busy timeout"}
    task_service.update_task(
        db, task_id,
        status=task_service.STATUS_QUEUED,
        message="等待浏览器空闲…",
        result_json={"retries": retries},
    )
    time.sleep(3)      # 别立刻再抢，给别人留点时间
    task_queue.dispatch(task_id)
    return {"ok": False, "error": "browser busy", "requeued": True}


def run_task(task_id: str) -> dict:
    """执行一个采集任务（同步；worker 与进程内回退都用它）"""
    db = SessionLocal()
    lock_held = False
    try:
        task = task_service.get_task(db, task_id)
        if task is None:
            return {"ok": False, "error": "任务不存在"}

        # 1) 授权闸门：没授权就别跑，把提示带回去
        if not capture_auth.is_authorized():
            task_service.update_task(
                db, task_id,
                status=task_service.STATUS_FAILED,
                message="未授权自动采集：请在浏览器 SNAP 面板上点「授权 AI 采集」",
            )
            return {"ok": False, "error": "not authorized"}

        urls = list(task.get("urls") or [])
        module = _safe_name(task.get("module_name") or "采集")
        # 工作空间路径以**项目配置**为准（<根>/<项目名>），不要自己拼 id
        workspace = _resolve_workspace(db, task["project_id"])
        out_root = workspace / "AI-信息采集" / module

        # 2) 浏览器互斥锁（跨进程：API 进程 + 独立 worker 都受约束）
        if not infra.acquire_lock(BROWSER_LOCK_KEY, BROWSER_LOCK_TTL):
            return _requeue_when_busy(db, task_id, task)
        lock_held = True

        task_service.update_task(
            db, task_id,
            status=task_service.STATUS_RUNNING,
            total=len(urls),
            progress=0,
            message="正在启动浏览器…",
        )

        # 2) 浏览器
        if not _start_browser(workspace):
            task_service.update_task(
                db, task_id,
                status=task_service.STATUS_FAILED,
                message="后台浏览器启动失败",
            )
            return {"ok": False, "error": "browser start failed"}

        collected: list[dict] = []
        artifacts: list[str] = []
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                browser = p.chromium.connect_over_cdp(CDP_URL)
                ctx = browser.contexts[0] if browser.contexts else browser.new_context()
                # 开自己的页面，不抢 MCP 会话正在用的那个
                page = ctx.new_page()
                page.set_default_timeout(30000)

                for idx, url in enumerate(urls, 1):
                    if task_service.is_stop_requested(db, task_id):
                        task_service.update_task(
                            db, task_id,
                            status=task_service.STATUS_CANCELED,
                            message="用户已终止",
                        )
                        return {"ok": False, "error": "canceled"}

                    task_service.update_task(
                        db, task_id, progress=idx - 1,
                        message=f"正在采集 {idx}/{len(urls)}",
                    )
                    try:
                        page.goto(url, wait_until="domcontentloaded", timeout=45000)
                        page.wait_for_timeout(PAGE_WAIT_MS)
                        title = page.title()
                        func = _func_name(url, title)
                        target = out_root / func
                        (target / "img").mkdir(parents=True, exist_ok=True)
                        (target / "json").mkdir(parents=True, exist_ok=True)
                        seq = _next_seq(target)
                        seq_str = f"{seq:03d}"
                        shot = target / "img" / f"screenshot_{seq_str}.png"
                        dom_path = target / "json" / f"dom_{seq_str}.json"
                        page.screenshot(path=str(shot), full_page=False)
                        try:
                            snapshot = page.locator("body").aria_snapshot(timeout=8000)
                        except Exception:  # noqa: BLE001
                            snapshot = page.inner_text("body")[:8000]
                        dom_path.write_text(
                            json.dumps(
                                {
                                    "content": snapshot,
                                    "img": f"img/{shot.name}",
                                    "module": module,
                                    "func": func,
                                    "desc": "",
                                    "url": page.url,
                                    "title": title,
                                    "batchId": task_id,
                                    "collected_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                },
                                ensure_ascii=False,
                                indent=1,
                            ),
                            encoding="utf-8",
                        )
                        rel = target.relative_to(workspace).as_posix()
                        collected.append({"url": page.url, "title": title, "func": func})
                        for f in (shot, dom_path):
                            obj = f"{task['project_id']}/{rel}/{f.parent.name}/{f.name}"
                            if infra.upload_file(str(f), obj):
                                artifacts.append(obj)
                    except Exception as exc:  # noqa: BLE001 - 单页失败不终止整批
                        logger.warning("[collect_task] 采集失败 %s：%s", url, exc)
                        collected.append({"url": url, "error": str(exc)[:200]})

                task_service.update_task(
                    db, task_id, progress=len(urls),
                    message=f"已采集 {len(collected)}/{len(urls)}",
                )
                # 只关**自己的**页面；共享浏览器不关
                # （登录态要留着给下一个会话用；要关用 aiqe-web-cli close）
                try:
                    page.close()
                except Exception:  # noqa: BLE001
                    pass
        finally:
            pass

        ok_count = sum(1 for item in collected if not item.get("error"))
        failed_count = len(collected) - ok_count
        result = {
            "collected": ok_count,
            "failed": failed_count,
            "items": collected,
            "artifacts": artifacts,
            "outputDir": str(out_root),
        }
        # **全部失败不能报成功** —— 否则调用方以为采到了，其实是空的
        if collected and ok_count == 0:
            first_error = next(
                (i.get("error", "") for i in collected if i.get("error")), ""
            )
            task_service.update_task(
                db, task_id,
                status=task_service.STATUS_FAILED,
                progress=len(urls),
                message=f"全部页面采集失败：{first_error}"[:500],
                result_json=result,
                output_dir=str(out_root),
            )
            return {"ok": False, "error": first_error, "result": result}
        message = (
            f"采集完成（{ok_count}/{len(urls)}）"
            if not failed_count
            else f"采集完成（{ok_count}/{len(urls)} 成功，{failed_count} 失败）"
        )
        task_service.update_task(
            db, task_id,
            status=task_service.STATUS_SUCCESS,
            progress=len(urls),
            message=message,
            result_json=result,
            output_dir=str(out_root),
        )
        return {"ok": True, "result": result}
    except Exception as exc:  # noqa: BLE001
        logger.exception("[collect_task] 任务执行失败")
        try:
            task_service.update_task(
                db, task_id, status=task_service.STATUS_FAILED,
                message=f"任务失败：{exc}"[:500],
            )
        except Exception:  # noqa: BLE001
            pass
        return {"ok": False, "error": str(exc)}
    finally:
        if lock_held:
            infra.release_lock(BROWSER_LOCK_KEY)
        db.close()
