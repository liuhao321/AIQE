"""浏览器 MCP：授权边界 + 登录检测（不打桩真浏览器）"""
from __future__ import annotations

import sys

import pytest


from app.modules.browser_mcp import server


class _FakeLocator:
    def __init__(self, count: int):
        self._count = count

    def count(self) -> int:
        return self._count


class _FakePage:
    def __init__(self, url: str = "", password_fields: int = 0):
        self.url = url
        self._password_fields = password_fields

    def locator(self, _selector: str) -> _FakeLocator:
        return _FakeLocator(self._password_fields)


def test_login_url_is_detected():
    assert server._looks_like_login("https://x.com/login?redirect=1") is True
    assert server._looks_like_login("https://x.com/signin") is True
    assert server._looks_like_login("https://x.com/vehicles") is False


def test_password_field_means_needs_login():
    """未登录时站点可能停在原路径 —— 页面有密码框才算要登录"""
    assert server._page_needs_login(_FakePage("https://x.com/vehicles", 1)) is True
    assert server._page_needs_login(_FakePage("https://x.com/vehicles", 0)) is False
    assert server._page_needs_login(_FakePage("https://x.com/login", 0)) is True


def test_capture_requires_authorization(monkeypatch):
    """落盘采集需要授权；浏览不需要"""
    monkeypatch.setattr(server.auth, "is_authorized", lambda: False)
    out = server.browser_capture("测试模块")
    assert '"ok": false' in out
    assert "not authorized" in out


def test_capture_allowed_when_authorized(monkeypatch, tmp_path):
    """有授权时，采集会真的落盘（用假 page 顶替）"""
    monkeypatch.setattr(server.auth, "is_authorized", lambda: True)
    monkeypatch.setattr(server, "_STATE", {
        "pw": None, "browser": None, "context": None, "page": None,
        "workspace": str(tmp_path), "output_root": "AI-信息采集",
        "headless": True, "headed": False, "timeout_ms": 5000,
        "batch": None, "seq": 0,
    })

    class _Page:
        url = "https://x.com/vehicles"

        def title(self):
            return "车辆页"

        def content(self):
            return "<html>vehicles</html>"

        def screenshot(self, path=None, full_page=False):
            from pathlib import Path

            Path(path).write_bytes(b"PNG")

    monkeypatch.setitem(server._STATE, "page", _Page())
    out = server.browser_capture("档案")
    assert '"ok": true' in out
    files = list((tmp_path / "AI-信息采集").rglob("*.png"))
    assert files, "应该产出截图"
