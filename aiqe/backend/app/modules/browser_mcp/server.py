# -*- coding: utf-8 -*-
"""AIQE 浏览器 MCP（Playwright）：把网页操作与采集能力暴露给智能体

为什么不用现成的 aiqe-web-record：
    它是**人工交互式前台进程**（开有头浏览器 + SNAP 悬浮球，等人点一下），
    智能体调用它会一直占着 Bash 工具（最长 600 秒）→ 表现为「永远卡住」。
本 MCP 是**命令式**的：每条工具调用都有超时、立刻返回，不阻塞对话。

产物落盘（与工作空间文件树一致）：
    <workspace>/AI-信息采集/<模块>/<功能点>/
        img/screenshot_001.png     # 截图
        json/dom_001.json          # 页面 DOM（content + img 相对路径）

授权：AI 自动驱动浏览器需要用户在 SNAP 面板点过「授权 AI 采集」
（见 auth.py；未授权时工具直接返回授权提示，不做任何事）。

启动（由 MCP 中心的配置拉起，用项目虚拟环境的 python）：
    python server.py --workspace "<项目工作空间>" [--headed] [--timeout 30]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

try:
    # 作为包导入时（app.modules.browser_mcp.server）
    from . import auth
except ImportError:  # noqa: PLC0415
    # **以脚本方式直接运行**（MCP 中心的配置就是这样启动的：
    # python server.py --workspace ...），此时没有包上下文，
    # 相对导入会直接失败 → 整个 MCP 服务起不来（表现为「MCP 浏览器不可用」）
    import auth  # type: ignore[no-redef]  # noqa: F401  # 同目录模块

# ============================================================
# 全局状态（单例浏览器 + 页面）
# ============================================================
_STATE: dict[str, Any] = {
    "pw": None,
    "browser": None,
    "context": None,
    "page": None,
    "headed": False,
    "workspace": None,
    "output_root": None,
    "headless": True,
    "timeout_ms": 30000,
    "batch": None,
    "seq": 0,
}

server = MCPServer(
    name="aiqe-browser",
    instructions=(
        "浏览器自动化与网页采集（MCP 工具）："
        "browser_navigate 打开页面（返回 needs_login 表示要登录）→ "
        "browser_request_login 请用户在可见窗口里手动登录（不需要采集授权，登录态会被记住）→ "
        "browser_snapshot 看页面元素 → "
        "browser_click / browser_fill / browser_type 操作 → "
        "browser_capture 一键采集（截图 + DOM 落盘到「AI-信息采集」目录，**这一步需要采集授权**）。"
        "所有调用都有超时，不会长时间阻塞。"
    ),
)


# ============================================================
# 工具函数
# ============================================================
def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def _error(exc: Exception) -> str:
    return _json({"ok": False, "error": f"{type(exc).__name__}: {exc}"})


def _require_page():
    """拿页面；没开就现开一个（惰性启动）"""
    if _STATE["page"] is None:
        _open()
    return _STATE["page"]


# ============================================================
# 共享浏览器宿主
# ============================================================
# 平台的自动化浏览器**只有一份**：aiqe-web-cli 的 daemon（CDP 9222）。
# 它用 persistent context，登录态存在 <工作空间>/.aiqe/user_data/9222/。
#
# 本 MCP 只是它的**门面**：连上去、开自己的页面、用完关自己的页面，
# 不关宿主（登录态要留着给别人用）。
#
# 为什么统一到一份：
#   - 登录态只有一份（不用登两次）
#   - 不会出现「AI 调的这个浏览器和采集用的那个不是一个」的错位
#   - 只有一个 Chromium 在跑，不会在桌面弹一堆窗口
#
# 人工录制（SNAP 面板）是**另一条路**：aiqe-web-record 自己开独立浏览器，
# 不共享这里 —— 录制要干净的会话，且面板要注入到页面里。

CDP_PORT = 9222
CDP_URL = f"http://127.0.0.1:{CDP_PORT}"


def _cdp_alive() -> bool:
    """共享浏览器（CDP 9222）在不在"""
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", CDP_PORT)) == 0


def _ensure_host_browser() -> None:
    """确保共享浏览器在跑；不在就起一个（aiqe-web-cli start）"""
    import subprocess
    import time

    if _cdp_alive():
        return
    from app.common.tool_cli import web_cli_cmd

    workspace = _STATE.get("workspace") or "."
    try:
        subprocess.Popen(
            [web_cli_cmd(), "start"],
            cwd=str(workspace),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"启动共享浏览器失败：{exc}") from exc
    deadline = time.time() + 45
    while time.time() < deadline:
        if _cdp_alive():
            return
        time.sleep(0.5)
    raise RuntimeError("共享浏览器（aiqe-web-cli, CDP 9222）启动失败，可手动执行 aiqe-web-cli start 查看报错")


def _user_data_dir() -> Path:
    """共享浏览器的 profile 目录（登录态在这里，由 daemon 持有）"""
    ws = Path(_STATE["workspace"] or ".")
    return ws / ".aiqe" / "user_data" / str(CDP_PORT)


def _open() -> None:
    """连到共享浏览器，开一个自己的页面

    这里**不做采集授权检查** —— 浏览（看看页面什么样、让用户登录）
    不是采集；只有落盘采集（browser_capture）才需要授权。
    """
    from playwright.sync_api import sync_playwright

    if _STATE["page"] is not None:
        return
    _ensure_host_browser()
    if _STATE["pw"] is None:
        _STATE["pw"] = sync_playwright().start()
    browser = _STATE["pw"].chromium.connect_over_cdp(CDP_URL)
    _STATE["browser"] = browser
    ctx = browser.contexts[0] if browser.contexts else browser.new_context()
    _STATE["context"] = ctx
    # 开**自己的**页面，不抢别人正在用的（后台采集任务也在这个浏览器里）
    page = ctx.new_page()
    page.set_default_timeout(_STATE["timeout_ms"])
    _STATE["page"] = page


def _close() -> None:
    """关掉**自己的**页面（共享浏览器不关 —— 登录态要留给下一个人用）"""
    page = _STATE.get("page")
    if page is not None:
        try:
            page.close()
        except Exception:  # noqa: BLE001 - 关不掉不该影响结果
            pass
        _STATE["page"] = None
    pw = _STATE.get("pw")
    if pw is not None:
        try:
            pw.stop()
        except Exception:  # noqa: BLE001
            pass
        _STATE["pw"] = None


def _user_data_dir() -> Path:
    """浏览器 profile 目录（固定 → **登录态留存**）

    用户手动登录一次之后，后续所有采集都带着这份登录态，
    不用反复登录（这是 persistent context 的核心价值）。
    """
    ws = Path(_STATE["workspace"] or ".")
    d = ws / ".aiqe" / "user_data" / "browser-mcp"
    d.mkdir(parents=True, exist_ok=True)
    return d


# 登录页的特征（URL 里出现这些词就认为需要人工登录）
_LOGIN_HINTS = ("login", "signin", "sign-in", "passport", "auth/")


def _looks_like_login(url: str) -> bool:
    """URL 看起来是登录页 → 需要请用户手动登录"""
    u = (url or "").lower()
    return any(h in u for h in _LOGIN_HINTS)


def _page_needs_login(page) -> bool:
    """页面是否要求登录

    只看 URL 不够：不少站点未登录时也停在原路径（SPA 渲染登录表单），
    所以再补一条判断 —— 页面里有密码输入框，就是需要人工登录。
    """
    if _looks_like_login(getattr(page, "url", "")):
        return True
    try:
        return page.locator('input[type="password"]').count() > 0
    except Exception:  # noqa: BLE001
        return False


def _open(headed: bool | None = None) -> None:
    """启动浏览器（默认无头；需要人工参与时切有头）

    **登录态是持久的**：用 persistent context + 固定 user_data_dir，
    用户手动登录一次，之后的采集都带着这个登录态。

    这里**不做采集授权检查** —— 浏览（看看页面什么样、让用户登录）
    不是采集；只有落盘采集（browser_capture）才需要授权。
    """
    from playwright.sync_api import sync_playwright

    want_headed = (not _STATE["headless"]) if headed is None else bool(headed)
    if _STATE["pw"] is None:
        _STATE["pw"] = sync_playwright().start()
    # 模式变了要重开（persistent 的登录态在磁盘上，重开不丢）
    if _STATE["context"] is not None and bool(_STATE.get("headed")) != want_headed:
        _close()
        # _close() 会把 playwright 也停掉，这里重新起一个
        if _STATE["pw"] is None:
            _STATE["pw"] = sync_playwright().start()
    # 有头模式下窗口最大化（--start-maximized + viewport 宽高给 0 = 跟随窗口实际尺寸）
    launch_args = ["--start-maximized"] if want_headed else []
    _STATE["context"] = _STATE["pw"].chromium.launch_persistent_context(
        user_data_dir=str(_user_data_dir()),
        headless=not want_headed,
        args=launch_args,
        viewport=({"width": 0, "height": 0} if want_headed
                  else {"width": 1440, "height": 900}),
        locale="zh-CN",
    )
    _STATE["browser"] = _STATE["context"].browser
    _STATE["headed"] = want_headed
    _STATE["page"] = (
        _STATE["context"].pages[0] if _STATE["context"].pages
        else _STATE["context"].new_page()
    )
    _STATE["page"].set_default_timeout(_STATE["timeout_ms"])


def _close() -> None:
    """关掉浏览器（进程退出前自动调）"""
    for key in ("context", "browser"):
        obj = _STATE.get(key)
        if obj is not None:
            try:
                obj.close()
            except Exception:  # noqa: BLE001 - 关不掉不该影响结果
                pass
            _STATE[key] = None
    pw = _STATE.get("pw")
    if pw is not None:
        try:
            pw.stop()
        except Exception:  # noqa: BLE001
            pass
        _STATE["pw"] = None
    _STATE["page"] = None


def _capture_root() -> Path:
    """采集根目录：<workspace>/AI-信息采集

    目录按**语义**组织，不套时间戳批次层（与 aiqe-web-record 保持一致）：
        AI-信息采集/<模块>/<功能点>/{img,json}/<NNN>.{png,json}
    """
    workspace = Path(_STATE["workspace"])
    return workspace / _STATE["output_root"]


def _next_seq(target_dir: Path) -> int:
    """同一功能点目录内续排序号（再采一次是 002，不覆盖旧图）"""
    img_dir = target_dir / "img"
    max_n = 0
    if img_dir.is_dir():
        for p in img_dir.glob("screenshot_*.png"):
            suffix = p.stem[len("screenshot_"):]
            if suffix.isdigit():
                max_n = max(max_n, int(suffix))
    return max_n + 1


# 页面元素抽取脚本：列出可交互元素 + 一个可用的定位方式
_SNAPSHOT_JS = """
() => {
  const sel = 'a,button,input,select,textarea,[role=button],[role=link],[role=tab],[onclick]';
  const out = [];
  document.querySelectorAll(sel).forEach((el, i) => {
    const rect = el.getBoundingClientRect();
    if (rect.width === 0 && rect.height === 0) return;
    const text = (el.innerText || el.value || el.getAttribute('aria-label') ||
                  el.getAttribute('placeholder') || '').trim().slice(0, 80);
    out.push({
      i: out.length,
      tag: el.tagName.toLowerCase(),
      type: el.getAttribute('type') || '',
      text,
      name: el.getAttribute('name') || '',
      id: el.id || '',
      testid: el.getAttribute('data-testid') || '',
      locator: (el.getAttribute('data-testid') && '[data-testid="' + el.getAttribute('data-testid') + '"]')
                || (el.id && '#' + CSS.escape(el.id))
                || (el.getAttribute('name') && el.tagName === 'INPUT' &&
                    '[name="' + el.getAttribute('name') + '"]')
                || (text && el.tagName === 'A' && 'text=' + JSON.stringify(text))
                || (text && (el.tagName === 'BUTTON' || el.getAttribute('role') === 'button') &&
                    'text=' + JSON.stringify(text))
                || (el.tagName === 'INPUT' && 'input[name="' + (el.getAttribute('name') || '') + '"]')
    });
  });
  return { title: document.title, url: location.href, elements: out };
}
"""


@server.tool()
def browser_navigate(url: str, wait_until: str = "load") -> str:
    """打开网页（http/https）。返回页面标题、最终 URL、是否成功。"""
    if not url or not re.match(r"^https?://", url.strip()):
        return _json({"ok": False, "error": "URL 必须以 http:// 或 https:// 开头"})
    try:
        page = _require_page()
        page.goto(url.strip(), wait_until=wait_until, timeout=_STATE["timeout_ms"])
        needs_login = _page_needs_login(page)
        return _json({
            "ok": True,
            "url": page.url,
            "title": page.title(),
            # 需要登录时给模型一个明确信号：调 browser_request_login 请用户手动登录
            # （这一步不需要采集授权）
            "needs_login": needs_login,
            "hint": ("页面跳到了登录页，请调 browser_request_login 让用户手动登录"
                     if needs_login else ""),
        })
    except Exception as e:  # noqa: BLE001
        return _error(e)


@server.tool()
def browser_request_login(url: str, wait_seconds: int = 180) -> str:
    """打开一个**可见的浏览器窗口**，请用户手动登录；登录态会被记住。

    什么时候用：采集页面时发现跳到了登录页（browser_navigate 返回 needs_login=true）。

    **这一步不需要采集授权** —— 它请用户参与，不是 AI 自主采集；
    用户在窗口里登录一次，登录态存进固定 profile，之后的采集都带着它。

    Args:
        url (str): 要打开的地址（站点根地址或登录页都行）。
        wait_seconds (int): 最多等用户登录多少秒（默认 180）。
    """
    try:
        _open()
        page = _STATE["page"]
        page.goto(url.strip(), wait_until="domcontentloaded", timeout=_STATE["timeout_ms"])
        deadline = time.time() + max(30, int(wait_seconds))
        logged_in = False
        while time.time() < deadline:
            if not _looks_like_login(page.url):
                logged_in = True
                break
            time.sleep(2)
        return _json({
            "ok": True,
            "logged_in": logged_in,
            "url": page.url,
            "user_data_dir": str(_user_data_dir()),
            "hint": (
                "登录成功，登录态已保存，后续采集都会带上"
                if logged_in else
                "等待超时：请让用户在该浏览器窗口完成登录后重新调一次本工具"
            ),
        })
    except Exception as e:  # noqa: BLE001
        return _error(e)


@server.tool()
def browser_snapshot(limit: int = 80) -> str:
    """查看当前页面的可交互元素（按钮/链接/输入框等），返回带序号的元素清单和定位方式。"""
    try:
        page = _require_page()
        data = page.evaluate(_SNAPSHOT_JS)
        elements = data.get("elements", [])[: max(1, int(limit))]
        return _json({
            "ok": True,
            "title": data.get("title"),
            "url": data.get("url"),
            "count": len(data.get("elements", [])),
            "elements": elements,
        })
    except Exception as e:  # noqa: BLE001
        return _error(e)


@server.tool()
def browser_click(target: str, timeout_ms: int = 10000) -> str:
    """点击元素。target 可以是 snapshot 返回的序号（字符串数字）或 CSS/文本定位方式。"""
    try:
        page = _require_page()
        loc = _resolve(page, target, timeout_ms)
        loc.click(timeout=timeout_ms)
        page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
        return _json({"ok": True, "clicked": target, "url": page.url, "title": page.title()})
    except Exception as e:  # noqa: BLE001
        return _error(e)


@server.tool()
def browser_fill(target: str, text: str, clear: bool = True) -> str:
    """给输入框填值（target 同 browser_click）。"""
    try:
        page = _require_page()
        loc = _resolve(page, target, 10000)
        if clear:
            loc.fill("")
        loc.fill(text)
        return _json({"ok": True, "filled": target})
    except Exception as e:  # noqa: BLE001
        return _error(e)


@server.tool()
def browser_type(target: str, text: str, delay_ms: int = 20) -> str:
    """逐字输入（模拟真人输入，用于触发联想/防抖逻辑）。"""
    try:
        page = _require_page()
        loc = _resolve(page, target, 10000)
        loc.click(timeout=10000)
        loc.type(text, delay=delay_ms)
        return _json({"ok": True, "typed": target})
    except Exception as e:  # noqa: BLE001
        return _error(e)


@server.tool()
def browser_press(key: str) -> str:
    """按键（Enter / Tab / Escape / ArrowDown 等）。"""
    try:
        page = _require_page()
        page.keyboard.press(key)
        return _json({"ok": True, "pressed": key})
    except Exception as e:  # noqa: BLE001
        return _error(e)


@server.tool()
def browser_evaluate(expression: str) -> str:
    """在页面里执行一段 JS 并返回结果（JSON 化）。"""
    try:
        page = _require_page()
        return _json({"ok": True, "result": page.evaluate(expression)})
    except Exception as e:  # noqa: BLE001
        return _error(e)


@server.tool()
def browser_capture(module: str = "", full_page: bool = False, note: str = "") -> str:
    """一键采集当前页面：截图 + DOM 落盘到「AI-信息采集」目录，返回文件路径。

    module：可选的子目录名（如「登录页加载」）；不传就用页面标题。

    **这一步需要采集授权**：落盘采集属于 AI 自主采集，
    要用户先在采集浏览器的 SNAP 面板点过「授权 AI 采集」。
    （浏览页面本身不需要授权 —— 需要人工参与时用 browser_request_login。）
    """
    if not auth.is_authorized():
        return _json({
            "ok": False,
            "error": "not authorized",
            "message": auth.NOT_AUTHORIZED_MESSAGE,
        })
    try:
        page = _require_page()
        root = _capture_root()
        sub = (module or page.title() or "page").strip() or "page"
        sub = re.sub(r'[\\/:*?"<>|]+', "_", sub)[:60]
        parts = [p.strip() for p in sub.split("-") if p.strip()] or ["page"]
        target_dir = root.joinpath(*parts)
        img_dir = target_dir / "img"
        json_dir = target_dir / "json"
        img_dir.mkdir(parents=True, exist_ok=True)
        json_dir.mkdir(parents=True, exist_ok=True)

        seq = _next_seq(target_dir)
        shot = img_dir / f"screenshot_{seq:03d}.png"
        dom = json_dir / f"dom_{seq:03d}.json"
        page.screenshot(path=str(shot), full_page=bool(full_page))
        html = page.content()
        dom.write_text(
            json.dumps(
                {
                    "content": html,
                    "img": f"img/{shot.name}",
                    "url": page.url,
                    "title": page.title(),
                    "note": note,
                    "capturedAt": datetime.now().isoformat(timespec="seconds"),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        return _json({
            "ok": True,
            "dir": str(target_dir),
            "screenshot": str(shot),
            "dom": str(dom),
            "url": page.url,
            "title": page.title(),
        })
    except Exception as e:  # noqa: BLE001
        return _error(e)


@server.tool()
def browser_screenshot(full_page: bool = False) -> str:
    """只截图（不落盘到采集目录），返回 base64 图片数据。"""
    try:
        page = _require_page()
        import base64

        data = page.screenshot(full_page=bool(full_page))
        return _json({
            "ok": True,
            "imageBase64": base64.b64encode(data).decode("ascii"),
            "url": page.url,
        })
    except Exception as e:  # noqa: BLE001
        return _error(e)


@server.tool()
def browser_close() -> str:
    """关闭浏览器（释放内存）。"""
    try:
        _close()
        return _json({"ok": True, "closed": True})
    except Exception as e:  # noqa: BLE001
        return _error(e)


def _resolve(page, target: str, timeout_ms: int):
    """把 target（序号 / CSS / text=）解析成 locator"""
    raw = (target or "").strip()
    if not raw:
        raise ValueError("target 不能为空")
    if raw.isdigit():
        data = page.evaluate(_SNAPSHOT_JS)
        elements = data.get("elements", [])
        idx = int(raw)
        if idx >= len(elements):
            raise ValueError(f"序号 {idx} 超出范围（共 {len(elements)} 个元素），先调 browser_snapshot")
        raw = elements[idx].get("locator") or ""
        if not raw:
            raise ValueError(f"序号 {idx} 对应元素无法定位，换用 CSS 选择器")
    if raw.startswith("text="):
        return page.get_by_text(json.loads(raw[5:])).first
    return page.locator(raw).first


# ============================================================
# 启动
# ============================================================
def _parse_args() -> None:
    parser = argparse.ArgumentParser(description="AIQE 浏览器 MCP")
    parser.add_argument("--workspace", required=True, help="项目工作空间路径")
    parser.add_argument("--output-root", default="AI-信息采集", help="采集产物根目录名（相对工作空间）")
    parser.add_argument("--headed", action="store_true", help="显示浏览器窗口（默认无头）")
    parser.add_argument("--timeout", type=int, default=30, help="单步超时秒数（默认 30）")
    args = parser.parse_args()
    _STATE["workspace"] = args.workspace
    _STATE["output_root"] = args.output_root
    _STATE["headless"] = not args.headed
    _STATE["timeout_ms"] = max(5, int(args.timeout)) * 1000


def main() -> int:
    _parse_args()
    try:
        server.run()
    finally:
        _close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
