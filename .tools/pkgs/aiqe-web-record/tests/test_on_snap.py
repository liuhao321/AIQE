import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from aiqe_web_record.session import RecorderSession


PAYLOAD = {"module": "电商-用户中心", "func": "登录", "desc": "输入正确的用户名和密码能正确登录"}


def _make_session(tmp_path: Path) -> RecorderSession:
    s = RecorderSession(url="https://example.com", output_root=str(tmp_path))
    # Mock the page dependency; AsyncMock so `await page.evaluate(...)` works.
    # locator 是同步返回的，用 MagicMock 才不会拿到协程。
    page = AsyncMock()
    page.title.return_value = "示例站点"
    locator = MagicMock()
    locator.aria_snapshot = AsyncMock(return_value="snap")
    page.locator = MagicMock(return_value=locator)
    s._page = page
    s._captures = 0
    return s


def _set_snapshot(s: RecorderSession, value) -> None:
    s._page.locator.return_value.aria_snapshot.return_value = value


def test_happy_path_writes_files_and_advances_seq(tmp_path: Path):
    s = _make_session(tmp_path)

    # Make the mocked screenshot actually write an empty PNG so png.exists() holds.
    s._page.screenshot.side_effect = lambda path, **kw: Path(path).write_bytes(b"")

    snapshot = {"role": "WebArea", "name": "Example", "children": []}
    s._page.evaluate.side_effect = [None, None]      # hide + restore
    _set_snapshot(s, snapshot)

    result = asyncio.run(s._on_snap(PAYLOAD))

    assert result["ok"] is True
    assert result["seq"] == "001"
    assert s._captures == 1

    # Multi-level path: <batch>/电商/用户中心/登录/{img,json}
    target = s._batch_dir / "电商" / "用户中心" / "登录"
    png = target / "img" / "screenshot_001.png"
    dom = target / "json" / "dom_001.json"
    assert png.exists(), f"expected PNG at {png}"
    assert dom.exists(), f"expected JSON at {dom}"
    payload = json.loads(dom.read_text(encoding="utf-8"))
    assert payload["content"] == snapshot
    assert payload["img"] == "img/screenshot_001.png"
    assert payload["module"] == "电商-用户中心"
    assert payload["func"] == "登录"
    assert payload["desc"] == "输入正确的用户名和密码能正确登录"
    # 溯源信息：批次号只是元数据，不再是目录名
    assert payload["batchId"] == s._batch_id
    assert payload["collectedAt"]
    assert payload["url"] == "https://example.com"

    s._page.locator.return_value.aria_snapshot.assert_called_once_with()
    s._page.screenshot.assert_called_once_with(
        path=str(png),
        full_page=False,
    )


def test_single_segment_module(tmp_path: Path):
    """module without '-' still creates a valid single-level folder."""
    s = _make_session(tmp_path)
    s._page.screenshot.side_effect = lambda path, **kw: Path(path).write_bytes(b"")
    s._page.evaluate.side_effect = [None, None]
    _set_snapshot(s, "snap")

    result = asyncio.run(s._on_snap({"module": "管理后台", "func": "用户列表", "desc": ""}))

    assert result["ok"] is True
    assert result["seq"] == "001"
    target = s._batch_dir / "管理后台" / "用户列表"
    assert (target / "img" / "screenshot_001.png").exists()
    payload = json.loads((target / "json" / "dom_001.json").read_text(encoding="utf-8"))
    assert payload["desc"] == ""      # desc optional, allowed to be empty
    assert payload["module"] == "管理后台"


def test_missing_module_falls_back_to_page_title(tmp_path: Path):
    """模块留空 → 用页面标题兜底，不该白采一次。"""
    s = _make_session(tmp_path)
    s._page.screenshot.side_effect = lambda path, **kw: Path(path).write_bytes(b"")
    s._page.evaluate.side_effect = [None, None]
    _set_snapshot(s, "snap")

    result = asyncio.run(s._on_snap({"module": "", "func": "登录", "desc": ""}))

    assert result["ok"] is True
    payload = json.loads(
        (s._batch_dir / "示例站点" / "登录" / "json" / "dom_001.json").read_text(encoding="utf-8")
    )
    assert payload["module"] == "示例站点"


def test_missing_func_falls_back_to_screenshot(tmp_path: Path):
    s = _make_session(tmp_path)
    s._page.screenshot.side_effect = lambda path, **kw: Path(path).write_bytes(b"")
    s._page.evaluate.side_effect = [None, None]
    _set_snapshot(s, "snap")

    result = asyncio.run(s._on_snap({"module": "电商", "func": "  ", "desc": ""}))

    assert result["ok"] is True
    payload = json.loads(
        (s._batch_dir / "电商" / "截图" / "json" / "dom_001.json").read_text(encoding="utf-8")
    )
    assert payload["func"] == "截图"


def test_none_payload_uses_defaults(tmp_path: Path):
    """payload 为 None 也要能采（外部命令没传参数时的兜底）。"""
    s = _make_session(tmp_path)
    s._page.screenshot.side_effect = lambda path, **kw: Path(path).write_bytes(b"")
    s._page.evaluate.side_effect = [None, None]
    _set_snapshot(s, "snap")

    result = asyncio.run(s._on_snap(None))

    assert result["ok"] is True
    assert s._captures == 1


def test_failure_does_not_increment_seq(tmp_path: Path, capsys):
    s = _make_session(tmp_path)
    s._page.evaluate.side_effect = [None, None]      # hide (ok), restore never reached
    s._page.locator.return_value.aria_snapshot.side_effect = RuntimeError("boom")

    result = asyncio.run(s._on_snap(PAYLOAD))

    # Core promise: failure does NOT count as a capture
    assert result["ok"] is False
    assert s._captures == 0
    # No files anywhere under the batch dir on failure.
    # (v3: the target dir is created before capture, so it may exist empty;
    # the screenshot may also be written. The contract is: no JSON, no
    # sequence advance, no leftover files with a higher seq number.)
    assert list((s._batch_dir / "电商" / "用户中心" / "登录" / "json").iterdir()) == []


def test_seq_is_independent_per_func_dir(tmp_path: Path):
    """不同功能点各自从 001 开始（目录语义独立，互不干扰）。"""
    s = _make_session(tmp_path)
    s._page.screenshot.side_effect = lambda path, **kw: Path(path).write_bytes(b"")
    s._page.evaluate.side_effect = [None, None, None, None]
    _set_snapshot(s, "snap")

    p1 = {"module": "电商-用户中心", "func": "登录", "desc": ""}
    p2 = {"module": "电商-用户中心", "func": "注册", "desc": ""}

    r1 = asyncio.run(s._on_snap(p1))
    r2 = asyncio.run(s._on_snap(p2))

    assert r1["seq"] == "001"
    assert r2["seq"] == "001"
    assert (s._batch_dir / "电商" / "用户中心" / "登录" / "img" / "screenshot_001.png").exists()
    assert (s._batch_dir / "电商" / "用户中心" / "注册" / "img" / "screenshot_001.png").exists()
