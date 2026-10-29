"""agent_sessions 模块测试：智能体会话管理

覆盖：
- 建会话：默认对话 / 带智能体（cwd、recordDir、agent_id、status、acp_session_id）
- 校验：项目 / 智能体不存在、跨项目访问 → 404
- 列表：按项目 / 智能体 / 状态过滤
- 停止 / 删除
- 会话消息：能从对话上下文里还原出来
- 工作目录 / 归档目录：选了智能体 → 工作目录仍是项目目录，归档目录是智能体自己的
"""
import pytest
from sqlalchemy import text

from app.db.session import SessionLocal
from app.modules.chat import service as chat_service

from .test_chat import FakeChatModel


@pytest.fixture
def fake_model(monkeypatch):
    """把 chat service 里用到的 build_model 换成假的模型（不联网）"""
    model = FakeChatModel()

    def _build_model(stream=False, config=None):
        return model

    monkeypatch.setattr(chat_service, "build_model", _build_model)
    return model


@pytest.fixture
def project(client, auth_header, tmp_path):
    """建一个测试项目，工作空间指向 tmp_path"""
    ws = tmp_path / "ws"
    ws.mkdir()
    r = client.post(
        "/api/projects",
        json={"name": "会话项目", "workspace_path": str(ws)},
        headers=auth_header,
    )
    assert r.status_code == 200, r.text
    return {"id": r.json()["data"]["id"], "workspace": ws}


def _create_agent(client, auth_header, project, name="接口智能体", **kw):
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


def _create_session(client, auth_header, project, agent_id="", **kw):
    """建一条会话记录"""
    payload = {"agent_id": agent_id, "session_type": "WEB界面分析", "title": "新会话"}
    payload.update(kw)
    r = client.post(
        "/api/agent-sessions",
        params={"projectId": project["id"]},
        json=payload,
        headers=auth_header,
    )
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True, r.text
    return r.json()["data"]


# ---------- 建会话 ----------

def test_create_session_without_agent(client, auth_header, project):
    """不选智能体 → 默认对话：cwd 是项目目录，状态 running"""
    data = _create_session(client, auth_header, project)

    assert data["agentId"] == ""
    assert data["agentName"] == ""
    assert data["status"] == "running"
    assert data["stopReason"] == ""
    assert data["cancelledAt"] is None
    assert data["acpSessionId"]
    assert data["sessionType"] == "WEB界面分析"
    assert data["title"] == "新会话"
    # cwd = 项目工作空间
    assert data["cwd"] == str(project["workspace"].resolve())
    # 默认对话不归档
    assert data["recordDir"] == ""


def test_create_session_defaults(client, auth_header, project):
    """不传 sessionType / title → 用默认值"""
    r = client.post(
        "/api/agent-sessions",
        params={"projectId": project["id"]},
        json={},
        headers=auth_header,
    )
    data = r.json()["data"]
    assert data["sessionType"] == "默认对话"
    assert data["title"] == "新会话"


def test_create_session_with_agent(client, auth_header, project):
    """选了智能体 → cwd 仍是项目工作空间，归档目录指向智能体自己的目录"""
    agent = _create_agent(client, auth_header, project, name="接口智能体")
    data = _create_session(client, auth_header, project, agent_id=agent["id"])

    assert data["agentId"] == agent["id"]
    assert data["agentName"] == "接口智能体"
    # cwd = 项目工作空间（选了智能体也一样）
    assert data["cwd"] == str(project["workspace"].resolve())
    # recordDir = <项目工作空间>/.aiqe/agents/agent_<时间戳>
    assert ".aiqe" in data["recordDir"].replace("\\", "/")
    assert "agents" in data["recordDir"].replace("\\", "/")
    assert data["recordDir"].startswith(str(project["workspace"].resolve()))


def test_create_session_agent_not_found(client, auth_header, project):
    """智能体不存在 → 404"""
    r = client.post(
        "/api/agent-sessions",
        params={"projectId": project["id"]},
        json={"agent_id": "ag-not-exist"},
        headers=auth_header,
    )
    assert r.status_code == 404
    assert r.json()["ok"] is False


def test_create_session_agent_cross_project(client, auth_header, project, tmp_path):
    """拿别的项目的智能体 id → 404（按「不存在」处理）"""
    agent = _create_agent(client, auth_header, project, name="A项目的")

    other_ws = tmp_path / "other"
    other_ws.mkdir()
    other = client.post(
        "/api/projects",
        json={"name": "别的项目", "workspace_path": str(other_ws)},
        headers=auth_header,
    ).json()["data"]

    r = client.post(
        "/api/agent-sessions",
        params={"projectId": other["id"]},
        json={"agent_id": agent["id"]},
        headers=auth_header,
    )
    assert r.status_code == 404


def test_create_session_project_not_found(client, auth_header):
    """项目不存在 → 404"""
    r = client.post(
        "/api/agent-sessions",
        params={"projectId": "p-not-exist"},
        json={},
        headers=auth_header,
    )
    assert r.status_code == 404


def test_create_session_requires_login(client, project):
    """没登录 → 401"""
    r = client.post(
        "/api/agent-sessions",
        params={"projectId": project["id"]},
        json={},
    )
    assert r.status_code == 401


# ---------- 列表 ----------

def test_list_sessions_empty(client, auth_header, project):
    """还没有会话 → 空列表"""
    r = client.get(
        "/api/agent-sessions",
        params={"projectId": project["id"]},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    assert r.json()["data"] == []


def test_list_sessions_sorted_by_time_desc(client, auth_header, project):
    """列表按创建时间倒序"""
    first = _create_session(client, auth_header, project)
    second = _create_session(client, auth_header, project)
    r = client.get(
        "/api/agent-sessions",
        params={"projectId": project["id"]},
        headers=auth_header,
    )
    ids = [x["id"] for x in r.json()["data"]]
    assert ids[0] == second["id"]
    assert first["id"] in ids


def test_list_sessions_filter_by_agent(client, auth_header, project):
    """按智能体过滤"""
    agent = _create_agent(client, auth_header, project, name="接口智能体")
    _create_session(client, auth_header, project, agent_id=agent["id"])
    _create_session(client, auth_header, project)

    r = client.get(
        "/api/agent-sessions",
        params={"projectId": project["id"], "agentId": agent["id"]},
        headers=auth_header,
    )
    data = r.json()["data"]
    assert len(data) == 1
    assert data[0]["agentId"] == agent["id"]


def test_list_sessions_filter_by_status(client, auth_header, project):
    """按状态过滤"""
    stopped = _create_session(client, auth_header, project)
    _create_session(client, auth_header, project)
    client.post(
        f"/api/agent-sessions/{stopped['id']}/stop",
        json={"reason": "用户停止"},
        headers=auth_header,
    )

    r = client.get(
        "/api/agent-sessions",
        params={"projectId": project["id"], "status": "stopped"},
        headers=auth_header,
    )
    data = r.json()["data"]
    assert len(data) == 1
    assert data[0]["id"] == stopped["id"]


def test_list_sessions_filter_by_project(client, auth_header, project, tmp_path):
    """按项目过滤（不同项目的会话互不可见）"""
    _create_session(client, auth_header, project)

    other_ws = tmp_path / "other"
    other_ws.mkdir()
    other = client.post(
        "/api/projects",
        json={"name": "别的项目", "workspace_path": str(other_ws)},
        headers=auth_header,
    ).json()["data"]
    _create_session(client, auth_header, {"id": other["id"], "workspace": other_ws})

    r = client.get(
        "/api/agent-sessions",
        params={"projectId": project["id"]},
        headers=auth_header,
    )
    assert len(r.json()["data"]) == 1


# ---------- 详情 / 停止 / 删除 ----------

def test_get_session(client, auth_header, project):
    """会话详情"""
    data = _create_session(client, auth_header, project)
    r = client.get(f"/api/agent-sessions/{data['id']}", headers=auth_header)
    assert r.json()["ok"] is True
    assert r.json()["data"]["id"] == data["id"]
    assert r.json()["data"]["acpSessionId"] == data["acpSessionId"]


def test_get_session_not_found(client, auth_header):
    """会话不存在 → 404"""
    r = client.get("/api/agent-sessions/as-not-exist", headers=auth_header)
    assert r.status_code == 404


def test_stop_session(client, auth_header, project):
    """停止会话 → status=stopped，记下原因和时间"""
    data = _create_session(client, auth_header, project)
    r = client.post(
        f"/api/agent-sessions/{data['id']}/stop",
        json={"reason": "用户停止"},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    stopped = r.json()["data"]
    assert stopped["status"] == "stopped"
    assert stopped["stopReason"] == "用户停止"
    assert stopped["cancelledAt"]


def test_stop_session_twice_is_idempotent(client, auth_header, project):
    """已经停过的会话再停一次 → 还是 stopped（不覆盖停止时间）"""
    data = _create_session(client, auth_header, project)
    first = client.post(
        f"/api/agent-sessions/{data['id']}/stop",
        json={"reason": "第一次"},
        headers=auth_header,
    ).json()["data"]
    second = client.post(
        f"/api/agent-sessions/{data['id']}/stop",
        json={"reason": "第二次"},
        headers=auth_header,
    ).json()["data"]
    assert second["stopReason"] == "第一次"
    assert second["cancelledAt"] == first["cancelledAt"]


def test_delete_session(client, auth_header, project):
    """删除会话 → 之后读不到"""
    data = _create_session(client, auth_header, project)
    r = client.delete(f"/api/agent-sessions/{data['id']}", headers=auth_header)
    assert r.json()["ok"] is True
    assert client.get(
        f"/api/agent-sessions/{data['id']}", headers=auth_header,
    ).status_code == 404


# ---------- 会话消息 ----------

def test_session_messages_are_restored(client, auth_header, fake_model, project):
    """会话里的消息能从对话上下文还原出来"""
    data = _create_session(client, auth_header, project)

    r = client.post(
        "/api/chat",
        json={"message": "你好", "session_id": data["acpSessionId"]},
        headers=auth_header,
    )
    assert r.json()["ok"] is True, r.text

    r = client.get(
        f"/api/agent-sessions/{data['id']}/messages",
        headers=auth_header,
    )
    messages = r.json()["data"]
    assert len(messages) >= 2
    # 用户那条 + 助手那条（中间可能有思考消息，所以用「包含」而不是按下标取）
    assert any(m["role"] == "user" and m["content"] == "你好" for m in messages)
    assert any(m["role"] == "assistant" and "AIQE 助手" in m["content"] for m in messages)


def test_session_messages_empty_without_conversation(client, auth_header, project):
    """还没聊过 → 空列表"""
    data = _create_session(client, auth_header, project)
    r = client.get(
        f"/api/agent-sessions/{data['id']}/messages",
        headers=auth_header,
    )
    assert r.json()["data"] == []


# ---------- 工作目录 / 归档目录 ----------

@pytest.mark.asyncio
async def test_chat_with_agent_still_uses_project_workspace(client, auth_header, fake_model, project):
    """选了智能体 → 文件工具的根目录**仍是项目目录**（智能体只带能力，不带走目录）"""
    agent = _create_agent(client, auth_header, project, name="接口智能体")
    db = SessionLocal()
    try:
        run = await chat_service.prepare_run(
            db,
            session_id="",
            user_id="u001",
            project_id=project["id"],
            stream=False,
            agent_id=agent["id"],
        )
    finally:
        db.close()

    assert run.workspace_root == str(project["workspace"].resolve())
    # 归档目录是智能体自己的目录（跟工作目录不是一个东西）
    assert run.record_dir
    assert run.record_dir != run.workspace_root
    assert run.record_dir.startswith(str(project["workspace"].resolve()))
    assert "agents" in run.record_dir.replace("\\", "/")


@pytest.mark.asyncio
async def test_chat_without_agent_uses_project_workspace(client, auth_header, fake_model, project):
    """不选智能体 → 文件工具的根目录还是项目目录（默认对话行为不变）"""
    db = SessionLocal()
    try:
        run = await chat_service.prepare_run(
            db,
            session_id="",
            user_id="u001",
            project_id=project["id"],
            stream=False,
        )
    finally:
        db.close()

    assert run.workspace_root == str(project["workspace"].resolve())
    # 默认对话不归档
    assert run.record_dir == ""


def test_agent_workspace_dir_is_created_if_missing(client, auth_header, project):
    """智能体目录被手工删了 → 建会话时补建（对话记录要往里写）"""
    agent = _create_agent(client, auth_header, project, name="接口智能体")
    from pathlib import Path

    agent_dir = Path(project["workspace"]) / ".aiqe" / "agents"
    for d in agent_dir.glob("agent_*"):
        for f in d.rglob("*"):
            if f.is_file():
                f.unlink()
        d.rmdir()

    data = _create_session(client, auth_header, project, agent_id=agent["id"])
    assert Path(data["recordDir"]).is_dir()
