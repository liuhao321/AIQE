"""控制通道：外部命令触发采集（不依赖页面点击）+ 授权闸门"""
import asyncio
import json
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from aiqe_web_record import auth
from aiqe_web_record.session import RecorderSession


def _make_session(tmp_path: Path) -> RecorderSession:
    s = RecorderSession(url="https://example.com", output_root=str(tmp_path))
    page = AsyncMock()
    page.title.return_value = "示例站点"
    locator = MagicMock()
    locator.aria_snapshot = AsyncMock(return_value="- dialog: 添加车辆")
    page.locator = MagicMock(return_value=locator)
    page.screenshot.side_effect = lambda path, **kw: Path(path).write_bytes(b"")
    page.evaluate.side_effect = [None, None]
    s._page = page
    return s


def _post(port: int, path: str, payload: dict) -> tuple:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with opener.open(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def _get(port: int, path: str) -> dict:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(f"http://127.0.0.1:{port}{path}", timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def test_shot_endpoint_triggers_capture(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(auth, "is_authorized", lambda *a, **k: True)
    s = _make_session(tmp_path)

    async def run() -> tuple:
        port = await s._start_control_server()
        # HTTP 请求是阻塞的，必须丢到线程里，否则事件循环被卡死 -> 服务永远回不来
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None,
            lambda: _post(
                port, "/shot", {"module": "车队管理", "func": "添加车辆", "desc": "d"}
            ),
        )

    status, result = asyncio.run(run())

    assert status == 200
    assert result["ok"] is True
    assert result["seq"] == "001"
    png = s._batch_dir / "车队管理" / "添加车辆" / "img" / "screenshot_001.png"
    assert png.exists()


def test_shot_endpoint_requires_authorization(tmp_path: Path, monkeypatch):
    """没授权 -> 403 且不产出文件（AI 的自动采集被拦住）"""
    monkeypatch.setattr(auth, "is_authorized", lambda *a, **k: False)
    s = _make_session(tmp_path)

    async def run() -> tuple:
        port = await s._start_control_server()
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None,
            lambda: _post(
                port, "/shot", {"module": "车队管理", "func": "添加车辆", "desc": "d"}
            ),
        )

    status, result = asyncio.run(run())

    assert status == 403
    assert result["ok"] is False
    assert "授权" in result["message"]
    assert not (s._batch_dir / "车队管理").exists()


def test_status_endpoint_reports_batch(tmp_path: Path):
    s = _make_session(tmp_path)

    async def run() -> dict:
        port = await s._start_control_server()
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, lambda: _get(port, "/status"))

    result = asyncio.run(run())

    assert result["ok"] is True
    assert result["batchId"] == s._batch_id
