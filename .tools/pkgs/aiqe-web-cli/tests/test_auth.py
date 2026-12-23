"""采集授权闸门的单元测试（全部打桩，不启动真实浏览器）。"""
from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest

from aiqe_web_cli import auth, cli
from aiqe_web_cli.state import BrowserStatus


@pytest.fixture()
def auth_file(tmp_path, monkeypatch):
    """把授权文件路径指到临时目录。"""
    path = tmp_path / "aiqe-web-record" / "authorization.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(auth, "auth_file_path", lambda: path)
    return path


def _write(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_no_file_not_authorized(auth_file):
    assert auth.is_authorized() is False


def test_valid_grant_is_authorized(auth_file):
    now = datetime(2026, 12, 15, 17, 0, 0)
    _write(auth_file, {
        "authorized": True,
        "scope": "auto_capture",
        "granted_at": now.isoformat(),
        "expires_at": (now + timedelta(hours=1)).isoformat(),
    })
    assert auth.is_authorized(now) is True


def test_expired_grant_is_not_authorized(auth_file):
    now = datetime(2026, 12, 15, 17, 0, 0)
    _write(auth_file, {
        "authorized": True,
        "scope": "auto_capture",
        "granted_at": (now - timedelta(hours=2)).isoformat(),
        "expires_at": (now - timedelta(hours=1)).isoformat(),
    })
    assert auth.is_authorized(now) is False


def test_broken_json_is_not_authorized(auth_file):
    auth_file.write_text("{ not json", encoding="utf-8")
    assert auth.is_authorized() is False


def test_wrong_scope_is_not_authorized(auth_file):
    now = datetime(2026, 12, 15, 17, 0, 0)
    _write(auth_file, {
        "authorized": True,
        "scope": "other_scope",
        "expires_at": (now + timedelta(hours=1)).isoformat(),
    })
    assert auth.is_authorized(now) is False


def test_authorized_false_is_not_authorized(auth_file):
    now = datetime(2026, 12, 15, 17, 0, 0)
    _write(auth_file, {
        "authorized": False,
        "scope": "auto_capture",
        "expires_at": (now + timedelta(hours=1)).isoformat(),
    })
    assert auth.is_authorized(now) is False


def test_evaluate_pure_function():
    now = datetime(2026, 12, 15, 17, 0, 0)
    payload = {
        "authorized": True,
        "scope": "auto_capture",
        "expires_at": (now + timedelta(minutes=30)).isoformat(),
    }
    assert auth.evaluate(payload, now) is True
    assert auth.evaluate(payload, now + timedelta(hours=1)) is False
    assert auth.evaluate(None, now) is False


def test_authorization_status_reports_reason(auth_file):
    status = auth.authorization_status()
    assert status["authorized"] is False
    assert status["reason"] == "not authorized"


def test_auth_file_path_uses_localappdata(monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", "C:\\Users\\tester\\AppData\\Local")
    path = auth.auth_file_path()
    assert path.name == "authorization.json"
    assert path.parent.name == "aiqe-web-record"


def test_start_blocked_when_not_authorized(monkeypatch, capsys):
    """未授权时 start 不启动浏览器，打印一行 JSON，退出码 3。"""
    monkeypatch.setattr(auth, "is_authorized", lambda *a, **k: False)

    spawned = []

    def fake_spawn(port, headless, debug, data_dir):
        spawned.append(port)

    monkeypatch.setattr(cli, "_spawn_daemon", fake_spawn)
    monkeypatch.setattr(cli.state, "is_running", lambda port: False)
    monkeypatch.setattr(cli.state, "clear_state", lambda port: None)
    monkeypatch.setattr(cli, "_precheck_port_free", lambda port: None)
    monkeypatch.setattr(
        cli.state, "wait_for_running",
        lambda port, timeout_s=30.0: BrowserStatus(True, port, 1234, None),
    )

    code = cli.main(["start", "--port", "9333"])

    assert code == 3
    assert spawned == []
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 1
    payload = json.loads(out[0])
    assert payload["ok"] is False
    assert payload["reason"] == "not authorized"
    assert "授权 AI 采集" in payload["message"]


def test_start_proceeds_when_authorized(monkeypatch, capsys):
    """已授权时 start 照旧启动浏览器。"""
    monkeypatch.setattr(auth, "is_authorized", lambda *a, **k: True)

    spawned = []

    def fake_spawn(port, headless, debug, data_dir):
        spawned.append(port)

    monkeypatch.setattr(cli, "_spawn_daemon", fake_spawn)
    monkeypatch.setattr(cli.state, "is_running", lambda port: False)
    monkeypatch.setattr(cli.state, "clear_state", lambda port: None)
    monkeypatch.setattr(cli, "_precheck_port_free", lambda port: None)
    monkeypatch.setattr(
        cli.state, "wait_for_running",
        lambda port, timeout_s=30.0: BrowserStatus(True, port, 1234, None),
    )
    monkeypatch.setattr(cli.Path, "mkdir", lambda *a, **k: None)

    code = cli.main(["start", "--port", "9333"])

    assert code == 0
    assert spawned == [9333]
