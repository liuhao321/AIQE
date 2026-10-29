"""chat 模块测试：选择智能体（请求里的 agent_id）

覆盖：
- 不选智能体 → 默认对话（原有行为不变）
- 选了智能体 → 用它绑定的模型 / Skill / MCP / 系统提示词
- 智能体不存在 / 跨项目访问 → 404
- 智能体绑定的模型被删 → 业务错误
"""
import json

import pytest
from sqlalchemy import text

from app.db.session import SessionLocal
from app.modules.agent_runtime import mcp as mcp_builder
from app.modules.agent_runtime import service as agent_runtime
from app.modules.chat import service

from .test_chat import FakeChatModel


@pytest.fixture
def fake_model(monkeypatch):
    """把 service 里用到的 build_model 换成假的模型，并记下用的哪份配置"""
    model = FakeChatModel()
    captured: dict = {}

    def _build_model(stream=False, config=None):
        captured["config"] = config
        return model

    monkeypatch.setattr(service, "build_model", _build_model)
    model.captured = captured
    return model


@pytest.fixture
def project(client, auth_header, tmp_path):
    """建一个测试项目，工作空间指向 tmp_path"""
    ws = tmp_path / "ws"
    ws.mkdir()
    r = client.post(
        "/api/projects",
        json={"name": "智能体对话项目", "workspace_path": str(ws)},
        headers=auth_header,
    )
    assert r.status_code == 200, r.text
    return {"id": r.json()["data"]["id"], "workspace": ws}


def _make_model(name="gpt-4o", provider="openai", model_code="gpt-4o") -> str:
    """在模型中心建一个模型，返回它的 id"""
    model_id = "m" + name.replace("-", "") + "001"
    db = SessionLocal()
    try:
        db.execute(
            text("""
                INSERT INTO models
                    (id, name, provider, model_code, base_url, api_key, is_default, created_at, updated_at)
                VALUES
                    (:id, :n, :p, :c, '', '', 0, 0, 0)
            """),
            {"id": model_id, "n": name, "p": provider, "c": model_code},
        )
        db.commit()
    finally:
        db.close()
    return model_id


def _write_skill(workspace, name: str, description: str = "一个技能") -> str:
    """在工作空间里建一个 Skill（.aiqe/skills/<name>/SKILL.md）"""
    d = workspace / ".aiqe" / "skills" / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {description}\n---\n\n# {name}\n\n技能正文\n",
        encoding="utf-8",
    )
    return name


def _write_mcp(workspace, name: str, server: dict) -> str:
    """在工作空间里建一个 MCP 配置（.aiqe/mcp/<name>.json）"""
    d = workspace / ".aiqe" / "mcp"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.json").write_text(
        json.dumps({"mcpServers": {name: server}}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return name


def _create_agent(client, auth_header, project, name="demo", **kw):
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


async def _prepare(project, agent_id="", model_id=""):
    """直接调 prepare_run，检查装配结果"""
    db = SessionLocal()
    try:
        return await service.prepare_run(
            db,
            session_id="",
            user_id="u001",
            project_id=project["id"],
            stream=False,
            model_id=model_id,
            agent_id=agent_id,
        )
    finally:
        db.close()


# ---------- 默认对话（不选智能体）----------

def test_chat_without_agent_keeps_default_flow(client, auth_header, fake_model):
    """不传 agent_id → 默认对话（回复正常，返回的 agent 是空串）"""
    r = client.post("/api/chat", json={"message": "你好"}, headers=auth_header)
    body = r.json()
    assert body["ok"] is True, body
    assert body["data"]["reply"] == "你好，我是 AIQE 助手"
    assert body["data"]["agent"] == ""


def test_chat_without_agent_uses_requested_model(client, auth_header, fake_model):
    """不选智能体 → 还是用请求里的 model_id"""
    model_id = _make_model(name="gpt-4o")
    client.post(
        "/api/chat",
        json={"message": "你好", "model_id": model_id},
        headers=auth_header,
    )
    assert fake_model.captured["config"]["id"] == model_id


# ---------- 选了智能体 ----------

def test_chat_with_agent_returns_agent_name(client, auth_header, fake_model, project):
    """选了智能体 → 回复里带上智能体名"""
    agent = _create_agent(client, auth_header, project, name="接口智能体")
    r = client.post(
        "/api/chat",
        json={"message": "你好", "project_id": project["id"], "agent_id": agent["id"]},
        headers=auth_header,
    )
    body = r.json()
    assert body["ok"] is True, body
    assert body["data"]["agent"] == "接口智能体"


def test_chat_agent_not_found_returns_404(client, auth_header, fake_model):
    """智能体不存在 → 404"""
    r = client.post(
        "/api/chat",
        json={"message": "你好", "agent_id": "ag-not-exist"},
        headers=auth_header,
    )
    assert r.status_code == 404
    assert r.json()["ok"] is False


def test_chat_agent_cross_project_returns_404(client, auth_header, fake_model, project, tmp_path):
    """拿别的项目的智能体 id 来用 → 404（按「不存在」处理）"""
    agent = _create_agent(client, auth_header, project, name="A项目的")

    other_ws = tmp_path / "other"
    other_ws.mkdir()
    other = client.post(
        "/api/projects",
        json={"name": "别的项目", "workspace_path": str(other_ws)},
        headers=auth_header,
    ).json()["data"]

    r = client.post(
        "/api/chat",
        json={"message": "你好", "project_id": other["id"], "agent_id": agent["id"]},
        headers=auth_header,
    )
    assert r.status_code == 404
    assert r.json()["ok"] is False


@pytest.mark.asyncio
async def test_agent_bound_model_wins_over_request_model(client, auth_header, fake_model, project):
    """智能体绑定了模型 → 用它的，不看请求里的 model_id"""
    agent_model = _make_model(name="agent-model", model_code="agent-model")
    request_model = _make_model(name="request-model", model_code="request-model")
    agent = _create_agent(
        client, auth_header, project, name="接口智能体", model=agent_model,
    )

    await _prepare(project, agent_id=agent["id"], model_id=request_model)
    assert fake_model.captured["config"]["id"] == agent_model


@pytest.mark.asyncio
async def test_agent_without_model_falls_back_to_request_model(client, auth_header, fake_model, project):
    """智能体没绑模型 → 仍然用请求里的 model_id"""
    request_model = _make_model(name="request-model", model_code="request-model")
    agent = _create_agent(client, auth_header, project, name="没绑模型的")

    await _prepare(project, agent_id=agent["id"], model_id=request_model)
    assert fake_model.captured["config"]["id"] == request_model


@pytest.mark.asyncio
async def test_agent_bound_model_deleted_raises_biz_error(client, auth_header, fake_model, project):
    """智能体绑定的模型被删了 → 业务错误（不静默换模型）"""
    model_id = _make_model(name="gone-model")
    agent = _create_agent(
        client, auth_header, project, name="模型没了", model=model_id,
    )
    db = SessionLocal()
    try:
        db.execute(text("DELETE FROM models WHERE id = :i"), {"i": model_id})
        db.commit()
    finally:
        db.close()

    with pytest.raises(Exception) as excinfo:
        await _prepare(project, agent_id=agent["id"])
    assert "模型" in str(excinfo.value)


@pytest.mark.asyncio
async def test_agent_system_prompt_is_applied(client, auth_header, fake_model, project):
    """智能体的系统提示词要真的用上"""
    agent = _create_agent(
        client, auth_header, project,
        name="接口智能体", system_prompt="你是一个专跑接口测试的助手。",
    )
    run = await _prepare(project, agent_id=agent["id"])
    prompt = await run.agent._get_system_prompt()
    assert "你是一个专跑接口测试的助手。" in prompt


@pytest.mark.asyncio
async def test_default_system_prompt_used_without_agent(client, auth_header, fake_model, project):
    """不选智能体 → 用平台默认提示词"""
    run = await _prepare(project)
    prompt = await run.agent._get_system_prompt()
    assert run.runtime is None
    assert prompt  # 默认提示词非空


@pytest.mark.asyncio
async def test_agent_bound_skills_are_loaded(client, auth_header, fake_model, project):
    """智能体绑定的 Skill 要装进工具集（且只装绑定的那些）"""
    _write_skill(project["workspace"], "huace-pc-testpoint", "生成测试点")
    _write_skill(project["workspace"], "huace-pc-case-generator", "生成用例")
    _write_skill(project["workspace"], "not-bound", "没绑的技能")

    agent = _create_agent(
        client, auth_header, project, name="接口智能体",
        skills=["huace-pc-testpoint", "huace-pc-case-generator"],
    )
    run = await _prepare(project, agent_id=agent["id"])

    assert run.runtime.skill_names == ["huace-pc-testpoint", "huace-pc-case-generator"]
    assert run.runtime.missing_skills == []

    # 工具集里能看到这些 Skill（Skill 不是工具，是「Skill 查看器」读的对象）
    skills = await run.agent.toolkit._get_available_skills()
    assert set(skills) == {"huace-pc-testpoint", "huace-pc-case-generator"}
    assert "not-bound" not in skills

    # 系统提示词里也列出了这些技能
    prompt = await run.agent._get_system_prompt()
    assert "huace-pc-testpoint" in prompt
    assert "not-bound" not in prompt


@pytest.mark.asyncio
async def test_agent_missing_skill_is_skipped(client, auth_header, fake_model, project):
    """绑定的 Skill 被删了 → 跳过，不影响其它能力"""
    _write_skill(project["workspace"], "still-here", "还在的技能")
    agent = _create_agent(
        client, auth_header, project, name="接口智能体",
        skills=["still-here", "deleted-skill"],
    )
    run = await _prepare(project, agent_id=agent["id"])

    assert run.runtime.skill_names == ["still-here"]
    assert run.runtime.missing_skills == ["deleted-skill"]


@pytest.mark.asyncio
async def test_agent_bound_mcp_is_loaded(client, auth_header, fake_model, project):
    """智能体绑定的 MCP 要装进工具集"""
    _write_mcp(
        project["workspace"], "web-mcp",
        {"url": "https://example.com/mcp", "headers": {"X-Token": "t"}},
    )
    agent = _create_agent(
        client, auth_header, project, name="Web 智能体", mcp=["web-mcp"],
    )
    run = await _prepare(project, agent_id=agent["id"])
    try:
        assert len(run.runtime.mcp_clients) == 1
        client_obj = run.runtime.mcp_clients[0]
        assert client_obj.name == "web-mcp"
        assert client_obj.mcp_config.type == "http_mcp"
        assert client_obj.mcp_config.url == "https://example.com/mcp"
        assert run.runtime.missing_mcps == []
    finally:
        await agent_runtime.close_runtime(run.runtime)


@pytest.mark.asyncio
async def test_agent_missing_mcp_is_skipped(client, auth_header, fake_model, project):
    """绑定的 MCP 配置不在了 → 跳过"""
    agent = _create_agent(
        client, auth_header, project, name="Web 智能体", mcp=["not-there"],
    )
    run = await _prepare(project, agent_id=agent["id"])
    try:
        assert run.runtime.mcp_clients == []
        assert run.runtime.missing_mcps == ["not-there"]
    finally:
        await agent_runtime.close_runtime(run.runtime)


# ---------- MCP 客户端的构造规则 ----------

def test_mcp_stdio_config_becomes_stateful_client(project):
    """有 command 的 MCP → STDIO（有状态）客户端"""
    _write_mcp(
        project["workspace"], "cmd-mcp",
        {"command": "npx", "args": ["-y", "mcp-server-example"], "env": {"K": "V"}},
    )
    used: set[str] = set()
    client = mcp_builder.build_client(str(project["workspace"]), "cmd-mcp", used)
    assert client is not None
    assert client.is_stateful is True
    assert client.mcp_config.type == "stdio_mcp"
    assert client.mcp_config.command == "npx"
    assert client.mcp_config.args == ["-y", "mcp-server-example"]
    assert client.mcp_config.env == {"K": "V"}


def test_mcp_http_config_becomes_stateless_client(project):
    """有 url 的 MCP → HTTP（无状态）客户端"""
    _write_mcp(
        project["workspace"], "http-mcp",
        {"url": "https://example.com/mcp", "headers": {"A": "B"}},
    )
    used: set[str] = set()
    client = mcp_builder.build_client(str(project["workspace"]), "http-mcp", used)
    assert client is not None
    assert client.is_stateful is False
    assert client.mcp_config.type == "http_mcp"
    assert client.mcp_config.headers == {"A": "B"}


def test_mcp_name_is_sanitized_for_client(project):
    """MCP 名字里有非法字符 → 规整成 MCPClient 能接受的名字"""
    _write_mcp(project["workspace"], "接口 MCP", {"url": "https://example.com/mcp"})
    used: set[str] = set()
    client = mcp_builder.build_client(str(project["workspace"]), "接口 MCP", used)
    assert client is not None
    assert client.name == "MCP"


def test_mcp_duplicate_sanitized_names_do_not_collide(project):
    """两个名字规整后重名（"a b" 和 "a!b" 都是 "a_b"）→ 加后缀区分"""
    _write_mcp(project["workspace"], "a b", {"url": "https://example.com/mcp"})
    _write_mcp(project["workspace"], "a!b", {"url": "https://example.com/mcp"})
    used: set[str] = set()
    first = mcp_builder.build_client(str(project["workspace"]), "a b", used)
    second = mcp_builder.build_client(str(project["workspace"]), "a!b", used)
    assert first is not None and second is not None
    assert first.name == "a_b"
    assert second.name == "a_b_2"
    assert first.name != second.name


def test_mcp_missing_config_returns_none(project):
    """MCP 配置文件不存在 → None（跳过，不炸）"""
    assert mcp_builder.build_client(str(project["workspace"]), "nope", set()) is None


# ---------- 流式接口 ----------

def test_chat_stream_with_agent_reports_agent_name(client, auth_header, fake_model, project):
    """流式：start 事件里带上智能体名"""
    agent = _create_agent(client, auth_header, project, name="接口智能体")
    r = client.post(
        "/api/chat/stream",
        json={"message": "你好", "project_id": project["id"], "agent_id": agent["id"]},
        headers=auth_header,
    )
    assert r.status_code == 200

    import json as _json

    events = []
    for frame in r.text.split("\n\n"):
        for line in frame.splitlines():
            if line.startswith("data:"):
                events.append(_json.loads(line[5:].strip()))

    assert events[0]["type"] == "start"
    assert events[0]["agent"] == "接口智能体"
    assert events[-1]["type"] == "done"


def test_chat_stream_agent_not_found_gives_error_event(client, auth_header, fake_model):
    """流式：智能体不存在 → error 事件（而不是把连接打断）"""
    r = client.post(
        "/api/chat/stream",
        json={"message": "你好", "agent_id": "ag-not-exist"},
        headers=auth_header,
    )
    assert r.status_code == 200

    import json as _json

    events = []
    for frame in r.text.split("\n\n"):
        for line in frame.splitlines():
            if line.startswith("data:"):
                events.append(_json.loads(line[5:].strip()))

    assert events[-1]["type"] == "error"
    assert "智能体" in events[-1]["message"]
