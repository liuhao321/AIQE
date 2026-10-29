"""chat 模块测试：对话全文归档到智能体目录（record_store）

覆盖：
- 选了智能体 → 对话全文落盘到该智能体自己的目录
- 同一智能体的多个会话 → 各自独立存档，根目录是合并版
- 同一会话连发多轮 → 不重复（整体重写，不是追加）
- 默认对话（不选智能体）→ 不归档
- 归档失败 → 不影响对话（照常返回回复）
- 客户端传的 session_id → 规整过，不能穿越出智能体目录
"""
import json

import pytest

from app.modules.chat import record_store
from app.modules.chat import service

from .test_chat import FakeChatModel


@pytest.fixture
def fake_model(monkeypatch):
    """把 chat service 里用到的 build_model 换成假的模型（不联网）"""
    model = FakeChatModel()
    monkeypatch.setattr(service, "build_model", lambda stream=False, config=None: model)
    return model


@pytest.fixture
def project(client, auth_header, tmp_path):
    """建一个测试项目，工作空间指向 tmp_path"""
    ws = tmp_path / "ws"
    ws.mkdir()
    r = client.post(
        "/api/projects",
        json={"name": "归档项目", "workspace_path": str(ws)},
        headers=auth_header,
    )
    assert r.status_code == 200, r.text
    return {"id": r.json()["data"]["id"], "workspace": ws}


def _create_agent(client, auth_header, project, name="归档智能体", **kw):
    """在项目下建一个智能体"""
    payload = {"name": name, "description": "", "system_prompt": ""}
    payload.update(kw)
    r = client.post(
        "/api/agents",
        params={"projectId": project["id"]},
        json=payload,
        headers=auth_header,
    )
    assert r.json()["ok"] is True, r.text
    return r.json()["data"]


def _agent_dir(project, agent) -> object:
    """智能体自己的目录（绝对路径）"""
    from pathlib import Path

    rel = agent["workspacePath"].replace("\\", "/")
    return Path(project["workspace"]).resolve() / rel


def _parse_sse(body: str) -> list[dict]:
    """把 SSE 响应体拆成事件列表"""
    events = []
    for frame in body.split("\n\n"):
        for line in frame.splitlines():
            if line.startswith("data:"):
                events.append(json.loads(line[5:].strip()))
    return events


# ---------- 归档文件 ----------

def test_transcript_written_when_agent_selected(client, auth_header, fake_model, project):
    """选了智能体 → 对话全文落盘（人读的 md + 结构化的 json）"""
    agent = _create_agent(client, auth_header, project)
    r = client.post(
        "/api/chat",
        json={
            "message": "帮我给登录接口生成测试用例",
            "project_id": project["id"],
            "agent_id": agent["id"],
        },
        headers=auth_header,
    )
    assert r.json()["ok"] is True, r.text

    agent_dir = _agent_dir(project, agent)
    assert agent_dir.is_dir()

    md = (agent_dir / "conversation.md").read_text(encoding="utf-8")
    assert "帮我给登录接口生成测试用例" in md
    assert "你好，我是 AIQE 助手" in md
    assert "归档智能体" in md

    data = json.loads((agent_dir / "messages.json").read_text(encoding="utf-8"))
    roles = [m["role"] for m in data["messages"]]
    assert "user" in roles
    assert "assistant" in roles
    assert data["agentName"] == "归档智能体"
    assert data["messageCount"] == len(data["messages"])

    # 单会话的权威副本在 sessions/<id>/ 下
    sessions_dir = agent_dir / "sessions"
    assert sessions_dir.is_dir()
    sub = list(sessions_dir.iterdir())
    assert len(sub) == 1
    assert (sub[0] / "conversation.md").is_file()
    assert (sub[0] / "messages.json").is_file()


def test_transcript_per_session_subdir(client, auth_header, fake_model, project):
    """同一智能体聊两段 → 各自独立存档，根目录是合并版"""
    agent = _create_agent(client, auth_header, project)

    for sid, msg in (("sess-a", "第一段"), ("sess-b", "第二段")):
        r = client.post(
            "/api/chat",
            json={
                "message": msg,
                "session_id": sid,
                "project_id": project["id"],
                "agent_id": agent["id"],
            },
            headers=auth_header,
        )
        assert r.json()["ok"] is True, r.text

    agent_dir = _agent_dir(project, agent)
    sessions_dir = agent_dir / "sessions"
    names = sorted(p.name for p in sessions_dir.iterdir())
    assert len(names) == 2
    assert "sess-a" in names
    assert "sess-b" in names

    # 根目录的合并版包含两段
    merged = (agent_dir / "conversation.md").read_text(encoding="utf-8")
    assert "第一段" in merged
    assert "第二段" in merged

    merged_json = json.loads((agent_dir / "messages.json").read_text(encoding="utf-8"))
    assert merged_json["sessionCount"] == 2


def test_transcript_not_duplicated(client, auth_header, fake_model, project):
    """同一会话连发两轮 → 文件里每条消息只出现一次（整体重写，不是追加）"""
    agent = _create_agent(client, auth_header, project)
    for msg in ("第一轮问题", "第二轮问题"):
        r = client.post(
            "/api/chat",
            json={
                "message": msg,
                "session_id": "sess-same",
                "project_id": project["id"],
                "agent_id": agent["id"],
            },
            headers=auth_header,
        )
        assert r.json()["ok"] is True, r.text

    agent_dir = _agent_dir(project, agent)
    md = (agent_dir / "conversation.md").read_text(encoding="utf-8")
    assert md.count("第一轮问题") == 1
    assert md.count("第二轮问题") == 1

    data = json.loads((agent_dir / "messages.json").read_text(encoding="utf-8"))
    assert data["sessionCount"] == 1
    # 两条用户消息 + 两条回复
    assert len(data["messages"]) == 4


def test_no_transcript_without_agent(client, auth_header, fake_model, project):
    """默认对话（不选智能体）→ 不归档，项目下也不产生 .aiqe/agents 目录"""
    r = client.post(
        "/api/chat",
        json={"message": "你好", "project_id": project["id"]},
        headers=auth_header,
    )
    assert r.json()["ok"] is True, r.text

    assert not (project["workspace"] / ".aiqe" / "agents").exists()


def test_archive_failure_does_not_break_chat(client, auth_header, fake_model, project, monkeypatch):
    """归档失败 → 对话照常返回（不能因为写文件失败就报错）"""
    agent = _create_agent(client, auth_header, project)

    def _boom(**kwargs):
        raise OSError("磁盘满了")

    monkeypatch.setattr(service.record_store, "archive_transcript", _boom)

    r = client.post(
        "/api/chat",
        json={
            "message": "你好",
            "project_id": project["id"],
            "agent_id": agent["id"],
        },
        headers=auth_header,
    )
    body = r.json()
    assert body["ok"] is True, body
    assert body["data"]["reply"] == "你好，我是 AIQE 助手"


def test_unsafe_session_id_cannot_escape_agent_dir(client, auth_header, fake_model, project):
    """客户端传的 session_id 不能把文件写到智能体目录外面"""
    agent = _create_agent(client, auth_header, project)

    r = client.post(
        "/api/chat",
        json={
            "message": "你好",
            "session_id": "../../evil",
            "project_id": project["id"],
            "agent_id": agent["id"],
        },
        headers=auth_header,
    )
    assert r.json()["ok"] is True, r.text

    agent_dir = _agent_dir(project, agent)
    # 落在智能体目录的 sessions/ 下
    sessions_dir = agent_dir / "sessions"
    assert sessions_dir.is_dir()
    for p in sessions_dir.iterdir():
        assert p.is_dir()
        assert p.parent == sessions_dir
    # 目录外没有落任何东西
    assert not (project["workspace"].parent / "evil").exists()


def test_safe_session_id_blocks_traversal():
    """session_id 规整：去掉分隔符，且不同的原始值不撞名"""
    assert "/" not in record_store.safe_session_id("../../evil")
    assert "." not in record_store.safe_session_id("../../evil")
    assert record_store.safe_session_id("a/b") != record_store.safe_session_id("a_b")
    # 正常 id 不变
    assert record_store.safe_session_id("6f1c2d3e4b5a6978") == "6f1c2d3e4b5a6978"


# ---------- 接口回传的路径 ----------

def test_chat_response_carries_paths(client, auth_header, fake_model, project):
    """对话响应带上工作目录与归档目录"""
    agent = _create_agent(client, auth_header, project)
    r = client.post(
        "/api/chat",
        json={
            "message": "你好",
            "project_id": project["id"],
            "agent_id": agent["id"],
        },
        headers=auth_header,
    )
    data = r.json()["data"]
    assert data["workspace"] == str(project["workspace"].resolve())
    assert data["record_dir"] == str(_agent_dir(project, agent))


def test_chat_stream_start_frame_carries_paths(client, auth_header, monkeypatch, project):
    """SSE 的 start 帧带工作目录与归档目录，done 帧到达时文件已存在"""
    model = FakeChatModel(reply="你好呀", stream=True, chunks=["你", "好", "呀"])
    monkeypatch.setattr(service, "build_model", lambda stream=False, config=None: model)
    agent = _create_agent(client, auth_header, project)

    r = client.post(
        "/api/chat/stream",
        json={
            "message": "你好",
            "project_id": project["id"],
            "agent_id": agent["id"],
        },
        headers=auth_header,
    )
    events = _parse_sse(r.text)
    start = events[0]
    assert start["type"] == "start"
    assert start["workspace"] == str(project["workspace"].resolve())
    assert start["record_dir"] == str(_agent_dir(project, agent))
    assert events[-1]["type"] == "done"

    # done 之前已经落盘
    assert (_agent_dir(project, agent) / "conversation.md").is_file()


def test_session_record_dir_is_agent_dir(client, auth_header, project):
    """会话记录：cwd = 项目工作空间，recordDir = 智能体自己的目录"""
    agent = _create_agent(client, auth_header, project)
    r = client.post(
        "/api/agent-sessions",
        params={"projectId": project["id"]},
        json={"agent_id": agent["id"], "session_type": "WEB界面分析", "title": "新会话"},
        headers=auth_header,
    )
    data = r.json()["data"]
    assert data["cwd"] == str(project["workspace"].resolve())
    assert data["recordDir"] == str(_agent_dir(project, agent))
