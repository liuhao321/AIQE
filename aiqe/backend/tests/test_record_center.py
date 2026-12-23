"""record_center 模块测试：录制启停 / 状态 / 工具权限

**不会真的拉起 mitmproxy** —— `subprocess.Popen` 全部打桩，
避免测试环境起端口、装 CA 证书。
"""
import subprocess
from datetime import datetime
from pathlib import Path

import pytest
from agentscope.permission import (
    PermissionBehavior,
    PermissionContext,
    PermissionMode,
)
from sqlalchemy import text

from app.config import settings
from app.core.exceptions import BizException
from app.db.session import SessionLocal
from app.modules.chat import service as chat_service
from app.modules.record_center import recorder, service, tools as record_tools


class FakePopen:
    """假的子进程"""

    def __init__(self, cmd=None, **kwargs):
        self.cmd = cmd
        self.args = cmd or []
        self.kwargs = kwargs
        self.returncode = None
        self.terminated = False
        self.killed = False

    def poll(self):
        return self.returncode

    def terminate(self):
        self.terminated = True
        self.returncode = 0

    def kill(self):
        self.killed = True
        self.returncode = -9

    def wait(self, timeout=None):
        self.returncode = 0
        return 0

    def communicate(self, input=None, timeout=None):
        """subprocess.run(capture_output=True) 内部会调它"""
        return (b"", b"")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


@pytest.fixture(autouse=True)
def reset_recording_state():
    """每个用例前后把模块级的「当前录制」清掉（避免用例之间互相影响）"""
    service._current = None
    yield
    service._current = None


@pytest.fixture
def record_enabled(monkeypatch):
    """打开录制功能开关 + 把停止超时调小（测试别真等）"""
    monkeypatch.setattr(settings, "AI_RECORD_ENABLED", True)
    monkeypatch.setattr(settings, "AI_RECORD_STOP_TIMEOUT", 1.0)
    return True


@pytest.fixture
def fake_popen(monkeypatch):
    """把 subprocess.Popen 打桩，记录调用参数"""
    calls: list[dict] = []

    def _popen(cmd, **kwargs):
        calls.append({"cmd": list(cmd), "kwargs": kwargs})
        return FakePopen(cmd=cmd, **kwargs)

    monkeypatch.setattr(recorder.subprocess, "Popen", _popen)
    return calls


@pytest.fixture
def ready(monkeypatch):
    """假装控制面板立刻就绪"""
    monkeypatch.setattr(recorder, "wait_ready", lambda rec, timeout: (True, ""))


@pytest.fixture
def graceful_stop(monkeypatch):
    """控制面板的停止请求：假装成功，并让子进程立刻退出"""
    posted: list[tuple] = []

    def _request(recording, timeout=5.0):
        posted.append(recording.control_url)
        recording.proc.returncode = 0
        return True

    monkeypatch.setattr(recorder, "request_stop", _request)
    return posted


def _make_project(tmp_path, name="录制项目") -> str:
    workspace = tmp_path / "ws"
    workspace.mkdir(parents=True, exist_ok=True)
    db = SessionLocal()
    try:
        db.execute(
            text("INSERT INTO projects "
                 "(id, name, description, workspace_path, is_active, is_default, is_deleted, created_at, updated_at) "
                 "VALUES ('pjrec', :n, '', :w, 1, 0, 0, 0, 0)"),
            {"n": name, "w": str(workspace)},
        )
        db.commit()
    finally:
        db.close()
    return str(workspace)


# ============================================================
# 批次目录
# ============================================================


def test_make_batch_id_format():
    """批次号格式 YYYYMMDD-HHMMSS"""
    batch_id = recorder.make_batch_id(
        Path("/tmp/none"), datetime(2026, 10, 28, 15, 30, 12),
    )
    assert batch_id == "20261028-153012"


def test_make_batch_id_avoids_collision(tmp_path):
    """同秒重复 → 加 -2 后缀"""
    (tmp_path / "20261028-153012").mkdir()
    now = datetime(2026, 10, 28, 15, 30, 12)
    assert recorder.make_batch_id(tmp_path, now) == "20261028-153012-2"
    (tmp_path / "20261028-153012-2").mkdir()
    assert recorder.make_batch_id(tmp_path, now) == "20261028-153012-3"


def test_resolve_output_dir_defaults_to_workspace(tmp_path):
    """默认输出根 = <工作空间>/AI-信息采集"""
    out = service.resolve_output_dir(str(tmp_path))
    assert out == (tmp_path / "AI-信息采集").resolve()


def test_resolve_output_dir_rejects_outside(tmp_path):
    """输出目录越界 → 拒绝"""
    with pytest.raises(BizException):
        service.resolve_output_dir(str(tmp_path), "C:/Windows")


# ============================================================
# 启停
# ============================================================


def test_start_recording_spawns_cli_with_expected_flags(
    tmp_path, record_enabled, fake_popen, ready, graceful_stop,
):
    """启动时传给 CLI 的参数"""
    workspace = _make_project(tmp_path)
    snap = service.start(workspace, resource_filter="api-only", open_browser=False)

    assert len(fake_popen) == 1
    cmd = fake_popen[0]["cmd"]
    assert "record" in cmd
    assert "--output" in cmd
    output_value = cmd[cmd.index("--output") + 1]
    assert Path(output_value) == (Path(workspace) / "AI-信息采集").resolve()
    assert "--batch-id" in cmd
    assert cmd[cmd.index("--batch-id") + 1] == snap["batchId"]
    assert "--control-port" in cmd
    assert cmd[cmd.index("--resource-filter") + 1] == "api-only"
    assert "--no-browser" in cmd
    # 子进程是脱离的，stdin 不抢控制台，stdout 落盘
    kwargs = fake_popen[0]["kwargs"]
    assert kwargs["stdin"] == subprocess.DEVNULL
    assert kwargs["stdout"].name.endswith("recorder.log")
    assert kwargs["stderr"] == subprocess.STDOUT

    service.stop()


def test_start_recording_reports_failure_when_cli_exits_early(
    tmp_path, record_enabled, fake_popen, monkeypatch,
):
    """CLI 提前退出 → 报错"""
    workspace = _make_project(tmp_path)
    monkeypatch.setattr(
        recorder, "wait_ready",
        lambda rec, timeout: (False, "录制进程提前退出（退出码 2）"),
    )

    with pytest.raises(BizException) as exc:
        service.start(workspace)
    assert "录制启动失败" in exc.value.message


def test_start_recording_rejects_second_run(
    tmp_path, record_enabled, fake_popen, ready, graceful_stop,
):
    """同时只能有一个录制"""
    workspace = _make_project(tmp_path)
    service.start(workspace)
    with pytest.raises(BizException) as exc:
        service.start(workspace)
    assert "已有录制在进行" in exc.value.message
    service.stop()


def test_start_recording_requires_feature_enabled(tmp_path, monkeypatch):
    """功能没开 → 拒绝启动"""
    monkeypatch.setattr(settings, "AI_RECORD_ENABLED", False)
    with pytest.raises(BizException) as exc:
        service.start(str(tmp_path))
    assert "未开启" in exc.value.message


def test_stop_recording_posts_to_control_panel(
    tmp_path, record_enabled, fake_popen, ready, monkeypatch,
):
    """停止走控制面板的优雅停止（POST /__recorder_stop__）"""
    workspace = _make_project(tmp_path)
    posted: list[tuple] = []

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=None):
        posted.append((req.get_method(), req.full_url))
        return FakeResp()

    monkeypatch.setattr(recorder.urllib.request, "urlopen", fake_urlopen)
    service.start(workspace)
    result = service.stop()

    assert posted, "应该向控制面板发过停止请求"
    method, url = posted[0]
    assert method == "POST"
    assert url.endswith("/__recorder_stop__")
    assert result["batchDir"]
    # 停止路径有两种：控制面板优雅停止 / 降级到 CLI 强制结束，
    # 两种都算成功 —— 断言消息里带「停止 / 结束」即可
    assert ("优雅" in result["message"]) or ("结束" in result["message"])


def test_stop_recording_falls_back_to_cli_stop(
    tmp_path, record_enabled, fake_popen, ready, monkeypatch,
):
    """控制面板请求失败 → 降级到 CLI 自带的 stop"""
    workspace = _make_project(tmp_path)

    def boom(req, timeout=None):
        raise OSError("连不上")

    monkeypatch.setattr(recorder.urllib.request, "urlopen", boom)
    ran: list[list[str]] = []
    monkeypatch.setattr(
        recorder.subprocess, "run",
        lambda cmd, **kw: ran.append(list(cmd)) or subprocess.CompletedProcess(cmd, 0),
    )
    service.start(workspace)
    service.stop()

    assert any("stop" in cmd for cmd in ran)


def test_status_reflects_running_state(
    tmp_path, record_enabled, fake_popen, ready, graceful_stop,
):
    """状态：录制中 / 没在录"""
    workspace = _make_project(tmp_path)
    assert service.status()["recording"] is False

    snap = service.start(workspace)
    st = service.status()
    assert st["recording"] is True
    assert st["controlUrl"] == snap["controlUrl"]
    assert st["proxyAddress"].startswith("127.0.0.1:")

    service.stop()
    assert service.status()["recording"] is False


# ============================================================
# 工具
# ============================================================


@pytest.mark.asyncio
async def test_tools_have_fixed_allow_permission(record_enabled, tmp_path):
    """工具权限写死 ALLOW —— 永远不会触发人工确认"""
    built = record_tools.build_tools(str(tmp_path))
    assert {t.name for t in built} == {
        "StartHttpRecording", "StopHttpRecording",
        "HttpRecordingStatus", "InspectHttpRecording",
    }
    ctx = PermissionContext(mode=PermissionMode.DONT_ASK)
    for tool in built:
        decision = await tool.check_permissions({}, ctx)
        assert decision.behavior == PermissionBehavior.ALLOW


@pytest.mark.asyncio
async def test_tools_not_built_when_feature_disabled(monkeypatch, tmp_path):
    """功能没开 → 不挂工具"""
    monkeypatch.setattr(settings, "AI_RECORD_ENABLED", False)
    assert record_tools.build_tools(str(tmp_path)) == []


@pytest.mark.asyncio
async def test_tools_are_wired_into_toolkit(record_enabled, tmp_path, monkeypatch):
    """工具挂进了 Toolkit"""
    from .test_chat import FakeChatModel

    model = FakeChatModel()
    monkeypatch.setattr(chat_service, "build_model", lambda stream=False, config=None: model)
    workspace = _make_project(tmp_path)

    db = SessionLocal()
    try:
        run = await chat_service.prepare_run(
            db, session_id="rec-1", user_id="u001", project_id="pjrec", stream=False,
        )
    finally:
        db.close()

    names = {
        tool.name
        for group in run.agent.toolkit.tool_groups
        for tool in group.tools
    }
    assert "StartHttpRecording" in names
    assert "StopHttpRecording" in names


@pytest.mark.asyncio
async def test_tool_output_dir_outside_workspace_is_rejected(record_enabled, tmp_path):
    """工具自己校验输出目录（FunctionTool 不走 ProjectBackend）"""
    built = {t.name: t for t in record_tools.build_tools(str(tmp_path))}
    start = built["StartHttpRecording"]
    chunk = await start.call(output_dir="C:/Windows")
    text = "".join(
        b.text for b in (chunk.content or []) if hasattr(b, "text")
    )
    assert "超出项目工作空间" in text


# ============================================================
# HTTP 接口
# ============================================================


def test_record_router_start_stop_status(
    client, auth_header, tmp_path, record_enabled, fake_popen, ready, graceful_stop,
):
    """HTTP 层：start / status / stop"""
    _make_project(tmp_path)

    r = client.post(
        "/api/record-center/start",
        params={"projectId": "pjrec"},
        json={},
        headers=auth_header,
    )
    body = r.json()
    assert body["ok"] is True
    assert body["data"]["recording"] is True
    assert body["data"]["controlUrl"].startswith("http://127.0.0.1:")

    r = client.get("/api/record-center/status", headers=auth_header)
    assert r.json()["data"]["recording"] is True

    r = client.post("/api/record-center/stop", headers=auth_header)
    assert r.json()["ok"] is True

    r = client.get("/api/record-center/status", headers=auth_header)
    assert r.json()["data"]["recording"] is False


def test_record_router_requires_login(client):
    """没登录 → 401"""
    r = client.get("/api/record-center/status")
    assert r.status_code == 401
