"""Keyword executor shared by the server and the standalone desktop worker."""
import base64
import json
import re
import time
from contextlib import ExitStack
from urllib.parse import urlsplit, urljoin, quote

import httpx

VAR = re.compile(r"\{\{([A-Za-z_][A-Za-z0-9_]*)\}\}")
PRIVATE = re.compile(r"password|secret|token|authorization|cookie|passwd|密钥|密码|api.?key|private.?key", re.I)


class StepError(Exception):
    pass


def expand(value, context):
    if isinstance(value, dict):
        return {k: expand(v, context) for k, v in value.items()}
    if isinstance(value, list):
        return [expand(v, context) for v in value]
    if not isinstance(value, str):
        return value

    def lookup(m):
        if m[1] not in context:
            raise StepError("缺少变量 " + m[1])
        return context[m[1]]

    match = VAR.fullmatch(value)
    return lookup(match) if match else VAR.sub(lambda m: str(lookup(m)), value)


def field(obj, path):
    if path in ("", "$"):
        return obj
    for key in path.removeprefix("$.").split("."):
        if isinstance(obj, list) and key.isdecimal() and int(key) < len(obj):
            obj = obj[int(key)]
        elif isinstance(obj, dict) and key in obj:
            obj = obj[key]
        else:
            raise StepError("未找到字段 " + path[:100])
    return obj


def origin(url):
    try:
        p = urlsplit(url)
        if p.scheme in ("https", "http") and p.hostname and not p.username and not p.password:
            return p.scheme, p.hostname, p.port or (443 if p.scheme == "https" else 80)
    except ValueError:
        pass
    raise StepError("请配置有效的 HTTP 或 HTTPS 站点")


def destination(base, path):
    url = urljoin(base.rstrip("/") + "/", path)
    if "\\" in url or any(ord(c) < 32 for c in url) or origin(base) != origin(url):
        raise StepError("仅允许使用当前环境的目标站点")
    return url


def check(value, op, expected):
    if op == "exists":
        passed = value is not None
    elif op == "contains":
        passed = isinstance(value, (str, list, dict)) and expected in value
    elif op == "count":
        passed = isinstance(value, (list, str, dict)) and len(value) == int(expected)
    elif op == "eq":
        passed = json.dumps(value, sort_keys=True) == json.dumps(expected, sort_keys=True)
    else:
        raise StepError("不支持的断言")
    if not passed:
        raise StepError("断言未通过 · " + op)


class Mobile:
    """W3C Appium Android session, one attached device per worker."""

    def __init__(self, stack, timeout, device):
        if not device or not device.get("url") or not device.get("udid"):
            raise StepError("当前节点未配置 Appium 和设备")
        self.client = stack.enter_context(
            httpx.Client(base_url=device["url"], timeout=timeout, trust_env=False)
        )
        opts = {
            "platformName": "Android",
            "appium:automationName": "UiAutomator2",
            "appium:udid": device["udid"],
            "appium:noReset": True,
        }
        if device.get("package"):
            opts["appium:appPackage"] = device["package"]
        session = self.call("session", {"capabilities": {"alwaysMatch": opts}})
        self.root = "session/" + quote(session["sessionId"], safe="")
        stack.callback(self.client.delete, self.root)
        self.call(self.root + "/timeouts", {"implicit": timeout * 1000})

    def call(self, route, params=None):
        r = self.client.get(route) if params is None else self.client.post(route, json=params)
        r.raise_for_status()
        return r.json()["value"]

    def run(self, action, target, value):
        by = "accessibility id" if target.startswith("~") else "id"
        item = self.call(self.root + "/element", {"using": by, "value": target.removeprefix("~")})
        path = self.root + "/element/" + quote(next(iter(item.values())), safe="")
        if action == "tap":
            self.call(path + "/click", {})
        elif action == "type":
            self.call(path + "/value", {"text": str(value)})
        else:
            check(self.call(path + "/text"), "contains", str(value))


def single(plan, variables, data, browser, device, query, alive, capture=False):
    context = {**variables, **data}
    steps, response, page, mobile = [], None, None, None
    timeout = plan["timeout"]
    with ExitStack() as stack:
        client = stack.enter_context(httpx.Client(timeout=timeout, trust_env=False))
        for index, raw in enumerate(plan["steps"]):
            start = time.monotonic()
            row = {"index": index + 1, "action": raw["action"], "ok": False}
            steps.append(row)
            try:
                if not alive():
                    raise StepError("已停止执行")
                item = expand(raw, context)
                action = item["action"]
                target, value = str(item.get("target", "")), item.get("value", "")
                if action == "mock":
                    response = value
                elif action == "http":
                    url = destination(plan["base"], target)
                    options = value or {}
                    if not isinstance(options, dict) or options.keys() - {"headers", "params", "json"}:
                        raise StepError("请求配置只支持 headers、params、json")
                    if any(
                        k.lower()
                        in {"host", "proxy-authorization", "cookie", "content-length", "transfer-encoding"}
                        for k in options.get("headers", {})
                    ):
                        raise StepError("请移除由客户端维护的请求头")
                    with client.stream(item["method"], url, **options) as r:
                        row["status"] = r.status_code
                        if item["status"] != r.status_code:
                            raise StepError("状态码不符合预期，期望 " + str(item["status"]))
                        buf = bytearray()
                        for chunk in r.iter_bytes():
                            buf.extend(chunk)
                            if len(buf) > 2_000_000 or time.monotonic() - start > timeout:
                                raise StepError("响应超出 2 MB 或已超时")
                        try:
                            response = json.loads(buf)
                        except (ValueError, UnicodeError):
                            response = buf.decode("utf-8", "replace")
                elif action == "query":
                    if query is None:
                        raise StepError("数据库断言仅支持平台节点")
                    response = query(value)
                    row["rowCount"] = len(response)
                elif action == "extract":
                    context[item["saveAs"]] = field(response, target)
                elif action == "assert":
                    check(field(response, target), item["op"], value)
                elif action in ("tap", "type", "appText"):
                    mobile = mobile or Mobile(stack, timeout, device)
                    mobile.run(action, target, value)
                elif action == "open":
                    from playwright.sync_api import sync_playwright

                    url = destination(plan["base"], target)
                    if page is None:
                        pw = stack.enter_context(sync_playwright())
                        engine = getattr(pw, browser).launch(
                            headless=plan["headless"], timeout=timeout * 1000
                        )
                        stack.callback(engine.close)
                        page = engine.new_page(accept_downloads=False, service_workers="block")
                        page.set_default_timeout(timeout * 1000)

                        def restrict(route):
                            try:
                                destination(plan["base"], route.request.url)
                            except StepError:
                                return route.abort()
                            route.continue_()

                        page.context.route("**/*", restrict)
                    page.goto(url, wait_until="domcontentloaded")
                elif page is None:
                    raise StepError("请先添加打开页面步骤")
                else:
                    locator = (
                        page.get_by_text(target[5:], exact=True)
                        if target.startswith("text=")
                        else page.locator(target)
                    )
                    if action == "click":
                        locator.click()
                    elif action == "fill":
                        locator.fill(str(value))
                    elif action == "select":
                        locator.select_option(str(value))
                    elif action == "check":
                        locator.check()
                    elif action == "visible":
                        locator.wait_for(state="visible")
                    elif action == "text":
                        from playwright.sync_api import expect

                        expect(locator).to_contain_text(str(value), timeout=timeout * 1000)
                    else:
                        raise StepError("未知指令")
                row["ok"] = True
            except Exception as exc:
                row["error"] = str(exc)[:150] if isinstance(exc, StepError) else type(exc).__name__
                if (
                    capture
                    and page
                    and raw["action"] in {"open", "click", "fill", "select", "check", "visible", "text"}
                ):
                    try:
                        shot = page.screenshot(
                            type="jpeg",
                            quality=60,
                            timeout=2500,
                            mask=[page.locator("input,textarea,select,[contenteditable],iframe")],
                        )
                        if len(shot) < 300000:
                            row["image"] = base64.b64encode(shot).decode("ascii")
                    except Exception:
                        # Evidence collection must never replace the actual failure.
                        pass
                break
            finally:
                row["elapsed"] = round((time.monotonic() - start) * 1000)
    return steps


def execute(plan, variables, device=None, query=None, alive=lambda: True):
    results = []
    capture = plan.get("failureCapture", False)
    for browser in plan["browsers"]:
        for index, data in enumerate(plan["rows"], 1):
            for attempt in range(plan["retries"] + 1):
                if not alive():
                    return results
                try:
                    steps = single(plan, variables, data, browser, device, query, alive, capture)
                    if any(s.get("image") for s in steps):
                        capture = False
                except Exception as exc:
                    steps = [{"index": 0, "action": "runtime", "ok": False, "error": type(exc).__name__}]
                passed = bool(steps) and all(s["ok"] for s in steps)
                results.append(
                    {
                        "browser": browser,
                        "data": index,
                        "attempt": attempt + 1,
                        "passed": passed,
                        "steps": steps,
                    }
                )
                if passed:
                    break
    return results
