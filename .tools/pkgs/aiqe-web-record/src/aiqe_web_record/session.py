"""RecorderSession: headed browser + SNAP button + capture loop.

Uses Playwright's *async* API because the sync API deadlocks when
`page.evaluate` / `page.screenshot` are called from inside an
`expose_function` callback (the sync event loop cannot service a second
request while the first is in flight).
"""
from __future__ import annotations

import asyncio
import os
import re
import json
import sys
import traceback
from datetime import datetime
from pathlib import Path

from aiqe_web_record import auth
from aiqe_web_record.paths import (
    clear_session_info,
    generate_batch_id,
    make_batch_dir,
    next_seq,
    write_session_info,
)

SNAP_BUTTON_JS_PATH = (
    Path(__file__).parent / "assets" / "snap_button.js"
)
SNAP_FN_NAME = "__aiqe_snap__"
AUTH_FN_NAME = "__aiqe_authorize__"
AUTH_STATE_FN_NAME = "__aiqe_auth_state__"
STOP_FN_NAME = "__aiqe_stop__"


def _safe_name(name: str) -> str:
    """把标题洗成能当目录名的字符串"""
    cleaned = re.sub(r'[\/:*?"<>|]+', "_", (name or "").strip())
    return cleaned[:60].strip("_")

class RecorderSession:
    def __init__(self, url: str, output_root: str) -> None:
        self.url = url
        self.output_root = output_root
        self._batch_id = generate_batch_id()
        self._batch_dir = make_batch_dir(output_root, self._batch_id)
        self._captures = 0
        self._browser = None
        self._page = None
        self._control_server = None
        self._control_task = None
        self._stop_event = asyncio.Event()

    async def run(self) -> int:
        """Launch headed Chromium, attach button, block until browser closes."""
        from playwright.async_api import async_playwright

        snap_js = SNAP_BUTTON_JS_PATH.read_text(encoding="utf-8")

        try:
            async with async_playwright() as p:
                # 先写会话文件（status=starting）：
                # 浏览器启动要几秒，这期间 status 查询不能报「没有会话」，
                # 否则调用方会误判「启动失败」而反复重试。
                write_session_info(
                    {
                        "pid": os.getpid(),
                        "status": "starting",
                        "batchId": self._batch_id,
                        "batchDir": str(self._batch_dir),
                        "outputRoot": str(self.output_root),
                        "url": self.url,
                        "startedAt": datetime.now().isoformat(timespec="seconds"),
                    },
                )
                # 窗口最大化：--start-maximized 让 Chromium 铺满屏幕；
                # no_viewport=True → 页面尺寸跟随窗口实际尺寸
                self._browser = await p.chromium.launch(
                    headless=False,
                    args=["--start-maximized"],
                )
                try:
                    # no_viewport=True：页面尺寸跟随窗口实际大小。
                    # 给 viewport 宽高会让内容被压成窄条（宽度看着没最大化）。
                    self._page = await self._browser.new_page(no_viewport=True)
                    write_session_info(
                        {
                            "pid": os.getpid(),
                            "status": "running",
                            "batchId": self._batch_id,
                            "batchDir": str(self._batch_dir),
                            "outputRoot": str(self.output_root),
                            "url": self.url,
                            "startedAt": datetime.now().isoformat(timespec="seconds"),
                        },
                    )
                    await self._page.add_init_script(snap_js)
                    await self._page.expose_function(SNAP_FN_NAME, self._on_snap)
                    await self._page.expose_function(AUTH_FN_NAME, self._on_authorize)
                    await self._page.expose_function(
                        AUTH_STATE_FN_NAME, self._on_auth_state
                    )
                    await self._page.expose_function(STOP_FN_NAME, self._on_stop)
                    try:
                        await self._page.goto(
                            self.url, wait_until="domcontentloaded", timeout=60_000
                        )
                    except Exception as exc:
                        print(
                            f"[aiqe-web-record] navigation failed ({exc}); "
                            f"browser remains open",
                            file=sys.stderr,
                        )
                    # ---- 本地控制通道（外部触发采集 / 停止）----
                    # 被测系统的弹窗（原生 dialog / inert / 焦点陷阱）会让页面上的
                    # SNAP 面板点不动 —— 采集必须有一条**不依赖页面交互**的通道：
                    # 外部命令 POST /shot 直接驱动 _capture。
                    control_port = await self._start_control_server()
                    control_url = f"http://127.0.0.1:{control_port}"
                    write_session_info(
                        {
                            "pid": os.getpid(),
                            "status": "running",
                            "batchId": self._batch_id,
                            "batchDir": str(self._batch_dir),
                            "outputRoot": str(self.output_root),
                            "url": self.url,
                            "controlUrl": control_url,
                            "startedAt": datetime.now().isoformat(timespec="seconds"),
                        },
                    )
                    print(
                        f"[aiqe-web-record] control channel: {control_url} "
                        f"(POST /shot 触发采集, POST /stop 结束)",
                        flush=True,
                    )

                    # Block until browser is closed by user.
                    #
                    # On Windows, killing the chromium child from outside (or
                    # closing the browser window via the WM) does not reliably
                    # flip Playwright's `is_connected()` to False or fire the
                    # `disconnected` event — the Python driver keeps believing
                    # the browser is alive. So we also poll our own descendant
                    # chrome.exe processes via psutil and `os._exit(0)` as soon
                    # as none remain. That bypasses Playwright's hung cleanup.
                    try:
                        import psutil
                        _HAS_PSUTIL = True
                    except ImportError:
                        psutil = None  # type: ignore
                        _HAS_PSUTIL = False
                        print(
                            "[aiqe-web-record] psutil not installed; falling "
                            "back to disconnected-event only (browser close "
                            "may not auto-exit on Windows). "
                            "Install with: pip install psutil",
                            file=sys.stderr,
                        )

                    disconnected = asyncio.Event()
                    self._browser.on("disconnected", lambda _b: disconnected.set())
                    my_pid = os.getpid()

                    def _chromium_alive() -> bool:
                        if not _HAS_PSUTIL:
                            return self._browser.is_connected()
                        try:
                            for c in psutil.Process(my_pid).children(recursive=True):
                                if c.name().lower().startswith("chrome"):
                                    return True
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            pass
                        return False

                    try:
                        while True:
                            if disconnected.is_set():
                                break
                            if self._stop_event.is_set():
                                # 面板上点了「结束录制」
                                self._shutdown()
                                break
                            if not _chromium_alive():
                                # All chrome.exe gone → user closed the browser.
                                # Skip Playwright cleanup (which would hang) and
                                # exit the process directly.
                                clear_session_info()
                                os._exit(0)
                            try:
                                await asyncio.wait_for(
                                    disconnected.wait(), timeout=0.5
                                )
                            except asyncio.TimeoutError:
                                pass
                    except KeyboardInterrupt:
                        clear_session_info()
                        os._exit(0)
                finally:
                    clear_session_info()
                    try:
                        if self._browser.is_connected():
                            await self._browser.close()
                    except Exception:
                        pass
        except Exception as exc:
            msg = str(exc)
            hint = ""
            lower = msg.lower()
            if (
                "executable doesn't exist" in lower
                or "browser was not found" in lower
                or ("chromium" in lower and "found" in lower)
            ):
                hint = "\n  → run: playwright install chromium"
            print(
                f"[aiqe-web-record] browser session ended: {exc}{hint}",
                file=sys.stderr,
            )
            return 1

        print(f"[aiqe-web-record] batch dir: {self._batch_dir}")
        print(f"[aiqe-web-record] captures  : {self._captures}")
        return 0

    async def _start_control_server(self) -> int:
        """起一个只监听 127.0.0.1 的极简 HTTP 控制服务

        存在的意义：被测系统的弹窗（原生 dialog / inert / 焦点陷阱）会让
        页面上的采集面板点不动 —— 所以采集要有一条**不依赖页面交互**的通道。

        路由：POST /shot（body: {module,func,desc}）触发一次采集；
              POST /stop 结束会话；GET /status 返回状态。
        """
        import json

        async def handle(reader, writer):
            try:
                request_line = await reader.readline()
                if not request_line:
                    return
                parts = request_line.decode("utf-8", "replace").split()
                method = (parts[0] if parts else "").upper()
                path = parts[1] if len(parts) > 1 else "/"
                headers = {}
                while True:
                    line = await reader.readline()
                    if not line or line in (b"\r\n", b"\n"):
                        break
                    k, _, v = line.decode("utf-8", "replace").partition(":")
                    headers[k.strip().lower()] = v.strip()
                length = int(headers.get("content-length") or 0)
                raw = await reader.read(length) if length else b""
                try:
                    payload = json.loads(raw.decode("utf-8")) if raw else {}
                except Exception:
                    payload = {}
                if not isinstance(payload, dict):
                    payload = {}

                status = 404
                result: dict = {}
                stop_now = False
                if method == "POST" and path.rstrip("/") == "/shot":
                    # 外部触发 = AI 在采集，必须有用户在面板上的授权
                    if not auth.is_authorized():
                        result = {
                            "ok": False,
                            "error": "not authorized",
                            "message": (
                                "未授权自动采集：请在浏览器的 SNAP 面板上"
                                "点「授权 AI 采集」后再试"
                            ),
                        }
                        status = 403
                    else:
                        result = await self._capture(payload)
                        status = 200 if result.get("ok") else 500
                elif method == "POST" and path.rstrip("/") == "/stop":
                    result = {"ok": True, "stopping": True}
                    status = 200
                    stop_now = True
                elif method == "GET" and path.rstrip("/") == "/status":
                    result = {
                        "ok": True,
                        "batchId": self._batch_id,
                        "batchDir": str(self._batch_dir),
                        "captures": self._captures,
                    }
                    status = 200
                body_out = json.dumps(result, ensure_ascii=False, default=str).encode("utf-8")
                writer.write(
                    b"HTTP/1.1 " + str(status).encode()
                    + b" Content-Type: application/json; charset=utf-8\r\n"
                    + b"Content-Length: " + str(len(body_out)).encode() + b"\r\n"
                    + b"Connection: close\r\n\r\n" + body_out
                )
                await writer.drain()
                if stop_now:
                    # 响应写完再收尾，避免调用方拿不到回包
                    self._stop_event.set()
            except Exception:
                pass
            finally:
                try:
                    writer.close()
                except Exception:
                    pass

        server = await asyncio.start_server(handle, "127.0.0.1", 0)
        port = int(server.sockets[0].getsockname()[1])
        self._control_server = server
        # 必须持有 task 引用，否则可能被 GC 掉导致服务静默停止
        self._control_task = asyncio.create_task(server.serve_forever())
        return port

    async def _on_snap(self, payload: dict | None = None) -> dict:
        """面板上的 SNAP 点击入口

        用户自己点的采集**不需要授权** —— 授权只管外部（AI）触发的采集。
        """
        return await self._capture(payload or {})

    async def _on_authorize(self, payload: dict | None = None) -> dict:
        """面板上的「授权 AI 采集 / 取消授权」"""
        if bool((payload or {}).get("grant")):
            auth.grant()
        else:
            auth.revoke()
        state = auth.status()
        print(f"[aiqe-web-record] authorization: {state['reason']}", flush=True)
        return state

    async def _on_auth_state(self) -> dict:
        """面板显示当前授权状态"""
        return auth.status()

    async def _on_stop(self) -> dict:
        """面板上的「结束录制」：关浏览器 + 退掉录制进程"""
        self._stop_event.set()
        return {"ok": True, "stopping": True}

    def _shutdown(self) -> None:
        """收尾：杀 chromium 子进程 → 清会话文件 → 退出进程

        不能依赖 Playwright 的 close()（Windows 上会挂死），
        所以直接杀 chrome 子进程，再 os._exit。
        """
        try:
            import psutil

            me = psutil.Process(os.getpid())
            for child in me.children(recursive=True):
                if child.name().lower().startswith("chrome"):
                    try:
                        child.terminate()
                    except Exception:  # noqa: BLE001
                        pass
        except Exception:  # noqa: BLE001 - 没有 psutil 也要能退出
            pass
        clear_session_info()
        print("[aiqe-web-record] stopped by panel", flush=True)
        os._exit(0)

    async def _capture(self, payload: dict | None = None) -> dict:
        """采集一次：隐藏面板 → 截图 viewport → 抓 DOM → 恢复面板

        面板点击与外部命令（snapshot）共用这里，两条路产出完全一致。
        外部触发不依赖页面能否点击 —— 被测系统用原生 dialog / inert 时
        页面上的按钮可能点不动，但外部命令照样能抓到图。
        """
        page = self._page
        if page is None:
            return {"ok": False, "error": "no page"}

        # ---- Validate and unpack payload ----
        payload = payload or {}
        module = (payload.get("module") or "").strip()
        func = (payload.get("func") or "").strip()
        desc = (payload.get("desc") or "").strip()
        # 模块/功能留空也照常采集：用页面标题兜底，
        # 免得用户点了 SNAP 却什么都没写。
        if not module:
            try:
                title = str(await page.title() or "")
            except Exception:  # noqa: BLE001 - 标题拿不到不该拖垮采集
                title = ""
            module = _safe_name(title) or "未命名模块"
        if not func:
            func = "截图"

        # ---- Compute target directory under batch root ----
        # 模块用斜杠分级，保留 Track-Web 等名称中的连字符。
        module_parts = [p.strip() for p in module.split("/") if p.strip()]
        if not module_parts:
            return {"ok": False, "error": "模块不能为空"}
        module = "/".join(module_parts)
        func_parts = [func]  # func is treated as a single folder name
        # 目录按语义组织：AI-信息采集/<模块>/<功能点>/
        # 不再套时间戳批次层（用户要一眼看懂的模块/功能点结构）
        target_dir = self._batch_dir.joinpath(*module_parts, *func_parts)
        if any(part in (".", "..") or re.search(r'[\\/:*?"<>|\x00-\x1f]', part)
               or part.endswith((".", " ")) for part in (*module_parts, *func_parts)):
            return {"ok": False, "error": "模块或功能点包含非法目录名"}
        img_dir = target_dir / "img"
        json_dir = target_dir / "json"
        if any(folder.resolve() != folder for folder in (img_dir, json_dir)):
            return {"ok": False, "error": "采集目录不能使用链接"}
        img_dir.mkdir(parents=True, exist_ok=True)
        json_dir.mkdir(parents=True, exist_ok=True)

        # 序号在功能点目录内独立续排，不覆盖旧图
        new_seq = next_seq(target_dir)
        seq_str = f"{new_seq:03d}"
        img_path = img_dir / f"screenshot_{seq_str}.png"
        json_path = json_dir / f"dom_{seq_str}.json"
        if img_path.is_symlink() or json_path.is_symlink() or json_path.exists():
            return {"ok": False, "error": "采集文件冲突，请检查目录"}
        img_relpath = f"img/screenshot_{seq_str}.png"

        # ---- Capture ----
        try:
            await page.evaluate(
                "document.getElementById('__aiqe_panel__')?.classList.add('aiqe-hidden')"
            )
            await page.screenshot(path=str(img_path), full_page=False,
                                  mask=[page.locator('input[type=password]:visible')])
            dom = await page.locator("body").aria_snapshot()
            dom = re.sub(r'(?m)^(\s*- (?:textbox|searchbox|spinbutton|combobox)\b(?: "(?:[^"\\]|\\.)*")?(?: \[[^\n\]]*\])*):[^\n]+', r'\1: [已隐藏]', dom)
            dom = re.sub(r'(?m)^(\s*- /url: [^?#\n]*)[?#].*$', r'\1', dom)
            # No input values, form data, HTML or cookies in the locator catalog.
            elements = await page.evaluate(r"""() => {
              const result = [];
              for (const el of document.querySelectorAll(
                'button,a[href],input:not([type=hidden]),select,textarea,[role],[data-testid],[contenteditable=true]'
              )) {
                if (result.length >= 300) break;
                if (el.closest('#__aiqe_panel__') || !el.getClientRects().length) continue;
                const attr = k => el.getAttribute(k) || '';
                const name = (attr('aria-label') || attr('placeholder') || el.labels?.[0]?.innerText ||
                  (el.matches('a,button') && el.innerText) || attr('name') || attr('data-testid') || el.id || '').trim();
                if (!name || name.length > 70 || /@|\d{6}/.test(name)) continue;
                const selectors = [];
                for (const k of ['data-testid','aria-label','name','placeholder','id']) {
                  const v = attr(k);
                  if (!v || v.length > 90 || /@|\d{6}/.test(v)) continue;
                  const css = el.localName+'['+k+'="'+CSS.escape(v)+'"]';
                  if (document.querySelectorAll(css).length === 1) selectors.push(css);
                }
                if (!selectors.length && el.matches('a,button')) selectors.push('text='+name);
                if (selectors.length) result.push({name, selectors, type:attr('role') || el.type || el.localName,
                  disabled:!!el.disabled || attr('aria-disabled')==='true'});
              }
              return result;
            }""")
            await page.evaluate(
                "document.getElementById('__aiqe_panel__')?.classList.remove('aiqe-hidden')"
            )
        except Exception as exc:
            print(traceback.format_exc(), file=sys.stderr)
            return {"ok": False, "error": str(exc)}

        payload_out = {
            "content": dom,
            "elements": elements,
            "img": img_relpath,
            "module": module,
            "func": func,
            "desc": desc,
            "batchId": self._batch_id,
            "collectedAt": datetime.now().isoformat(timespec="seconds"),
            "url": page.url.split("#", 1)[0].split("?", 1)[0] + (
                "#/" + page.url.split("#/", 1)[1].split("?", 1)[0].split("#", 1)[0]
                if page.url.partition("#")[2].startswith("/") else ""
            ),
        }
        json_path.write_text(
            json.dumps(payload_out, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        self._captures += 1
        print(f"[aiqe-web-record] saved {img_path} + {json_path}")
        return {
            "ok": True,
            "seq": seq_str,
            "path": str(target_dir),
            "batchId": self._batch_id,
        }
