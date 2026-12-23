"""proxy 模块服务：服务端转发 HTTP 请求（绕过浏览器 CORS 限制）"""
import time as _time
from urllib.parse import urlencode

import httpx

from app.core.exceptions import BizException

# 浏览器/代理不允许手工控制的头（httpx 会自动生成）
_FORBIDDEN_HEADERS = {"host", "content-length", "connection", "transfer-encoding", "accept-encoding"}


def forward_request(
    method: str,
    url: str,
    headers: dict | None = None,
    params: dict | None = None,
    body: str | None = None,
    body_type: str = "raw",
    timeout: float = 30.0,
) -> dict:
    """转发 HTTP 请求并返回 {status, statusText, headers, body, time, url}"""
    method = (method or "GET").upper()
    if method not in {"GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"}:
        raise BizException(f"不支持的请求方法：{method}")
    if not url.lower().startswith(("http://", "https://")):
        raise BizException("URL 必须以 http:// 或 https:// 开头")

    # 过滤禁传头
    clean_headers = {
        str(k): str(v)
        for k, v in (headers or {}).items()
        if str(k).strip().lower() not in _FORBIDDEN_HEADERS
    }

    content = None
    data = None
    if body is not None and body != "" and method not in {"GET", "HEAD"}:
        if body_type == "json":
            clean_headers.setdefault("Content-Type", "application/json")
            content = body
        elif body_type == "form":
            # body 为 urlencoded 原文时直接透传；确保 content-type 正确
            clean_headers["Content-Type"] = "application/x-www-form-urlencoded"
            content = body
        else:
            content = body

    t0 = _time.perf_counter()
    try:
        with httpx.Client(verify=False, follow_redirects=True, timeout=timeout) as client:
            resp = client.request(
                method, url,
                headers=clean_headers,
                params=params or None,
                content=content,
                data=data,
            )
    except httpx.TimeoutException:
        raise BizException(f"请求超时（>{timeout}s），目标地址无响应")
    except httpx.HTTPError as e:
        raise BizException(f"请求失败：{type(e).__name__}: {e}")

    elapsed_ms = int((_time.perf_counter() - t0) * 1000)
    resp_headers = {k: v for k, v in resp.headers.items()}
    try:
        resp_text = resp.text
    except UnicodeDecodeError:
        resp_text = resp.content.decode("utf-8", errors="replace")

    return {
        "status": resp.status_code,
        "statusText": resp.reason_phrase or ("OK" if resp.is_success else ""),
        "headers": resp_headers,
        "body": resp_text,
        "time": elapsed_ms,
        "size": len(resp.content),
        "url": str(resp.url),
        "redirected": bool(resp.history),
    }
