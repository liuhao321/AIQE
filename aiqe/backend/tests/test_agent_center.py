"""agent_center 模块测试：智能体的列表 / 新增 / 编辑 / 删除

覆盖：
- 列表（空 / 有数据）、鉴权、参数校验
- 新增：工作空间目录真的建出来、DB 记录真的插入、绑定字段为空
- 新增：重名冲突、名称为空 / 超长
- 编辑：说明 + 系统提示词写回 DB、绑定字段保留、改名
- 删除：目录 + 记录都真的消失
- 项目隔离：两个项目各自看到自己的智能体，跨项目访问返回 404
- 路径安全：workspace_path 越界一律拒绝
"""
import re
from pathlib import Path

import pytest
from sqlalchemy import text

from app.db.session import SessionLocal

BASE = "/api/agents"

# 智能体工作空间目录名：agent_<14 位时间戳>
DIR_NAME_RE = re.compile(r"^agent_\d{14}(-\d+)?$")


@pytest.fixture
def project(client, auth_header, tmp_path):
    """建一个测试项目，工作空间指向 tmp_path"""
    ws = tmp_path / "ws"
    ws.mkdir()
    r = client.post(
        "/api/projects",
        json={"name": "智能体测试项目", "workspace_path": str(ws)},
        headers=auth_header,
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    return {"id": data["id"], "workspace": ws}


def _agents_dir(project) -> Path:
    return project["workspace"] / ".aiqe" / "agents"


def _db_rows() -> list[dict]:
    db = SessionLocal()
    try:
        rows = db.execute(text("SELECT * FROM agent_configs")).fetchall()
        return [dict(r._mapping) for r in rows]
    finally:
        db.close()


def _db_update(agent_id: str, **fields) -> None:
    """直接改库（模拟「绑定」功能写入绑定字段）"""
    sets = ", ".join(f"{k} = :{k}" for k in fields)
    db = SessionLocal()
    try:
        db.execute(text(f"UPDATE agent_configs SET {sets} WHERE id = :id"), {**fields, "id": agent_id})
        db.commit()
    finally:
        db.close()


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


def _create(client, auth_header, project, name="demo", **kw):
    payload = {"name": name, "description": "说明", "system_prompt": "你是助手"}
    payload.update(kw)
    r = client.post(BASE, params={"projectId": project["id"]}, json=payload, headers=auth_header)
    assert r.json()["ok"] is True, r.text
    return r.json()["data"]


# ---------- 列表 ----------

def test_list_empty(client, auth_header, project):
    r = client.get(BASE, params={"projectId": project["id"]}, headers=auth_header)
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["data"] == []


def test_list_requires_auth(client, project):
    r = client.get(BASE, params={"projectId": project["id"]})
    assert r.status_code == 401
    assert r.json()["ok"] is False


def test_list_requires_project_id(client, auth_header):
    r = client.get(BASE, headers=auth_header)
    assert r.json()["ok"] is False


def test_list_unknown_project_returns_404(client, auth_header):
    r = client.get(BASE, params={"projectId": "not-exist"}, headers=auth_header)
    assert r.status_code == 404
    assert r.json()["ok"] is False


def test_list_does_not_create_agents_dir(client, auth_header, project):
    """读接口不该顺手在磁盘上建目录"""
    client.get(BASE, params={"projectId": project["id"]}, headers=auth_header)
    assert not _agents_dir(project).exists()


# ---------- 新增 ----------

def test_create_agent_creates_workspace_dir(client, auth_header, project):
    """新增后 .aiqe/agents/ 下真的多出 agent_<时间戳> 目录"""
    data = _create(client, auth_header, project, name="my-agent")

    root = _agents_dir(project)
    assert root.is_dir()
    dirs = list(root.iterdir())
    assert len(dirs) == 1
    assert dirs[0].is_dir()
    assert DIR_NAME_RE.match(dirs[0].name), dirs[0].name

    # workspace_path 存的是相对路径
    assert data["workspacePath"] == f".aiqe/agents/{dirs[0].name}"


def test_create_agent_inserts_db_row(client, auth_header, project):
    """新增后 agent_configs 里真的插入一条记录"""
    data = _create(client, auth_header, project, name="db-agent", description="一句话说明")

    rows = _db_rows()
    assert len(rows) == 1
    row = rows[0]
    assert row["id"] == data["id"]
    assert row["name"] == "db-agent"
    assert row["description"] == "一句话说明"
    assert row["system_prompt"] == "你是助手"
    assert row["project_id"] == project["id"]
    assert row["enabled"] == 1
    assert row["created_at"] > 0
    assert row["updated_at"] > 0
    assert row["workspace_path"] == data["workspacePath"]


def test_create_agent_binding_fields_are_empty(client, auth_header, project):
    """不选绑定项 → model_id / skills / mcp_clients 一律留空"""
    data = _create(client, auth_header, project, name="empty-bind")
    row = [r for r in _db_rows() if r["id"] == data["id"]][0]
    assert row["model_id"] == ""
    assert row["skills"] == "[]"
    assert row["mcp_clients"] == "[]"

    # 接口返回的也是空数组
    assert data["model"] == ""
    assert data["skills"] == []
    assert data["mcp"] == []


def test_create_agent_writes_engine_fields(client, auth_header, project):
    """新增时写死 migration_pending=0 和 engine_code"""
    data = _create(client, auth_header, project, name="engine")
    row = [r for r in _db_rows() if r["id"] == data["id"]][0]
    assert row["migration_pending"] == 0
    assert row["engine_code"] == "AgentScope"

    # 接口也带出来
    assert data["migrationPending"] is False
    assert data["engineCode"] == "AgentScope"


def test_create_agent_multiline_prompt_roundtrips(client, auth_header, project):
    """多行系统提示词写进 DB 再读出来要一模一样"""
    prompt = "第一行\n第二行\n第三行"
    data = _create(client, auth_header, project, name="multi", system_prompt=prompt)
    row = [r for r in _db_rows() if r["id"] == data["id"]][0]
    assert row["system_prompt"] == prompt

    r = client.get(f"{BASE}/{data['id']}", params={"projectId": project["id"]}, headers=auth_header)
    assert r.json()["data"]["systemPrompt"] == prompt


def test_create_agent_appears_in_list(client, auth_header, project):
    _create(client, auth_header, project, name="listed")
    items = client.get(BASE, params={"projectId": project["id"]}, headers=auth_header).json()["data"]
    assert len(items) == 1
    assert items[0]["name"] == "listed"
    assert items[0]["description"] == "说明"


def test_create_two_agents_get_distinct_dirs(client, auth_header, project):
    """两个智能体 → 两个独立目录，互不覆盖"""
    a = _create(client, auth_header, project, name="a")
    b = _create(client, auth_header, project, name="b")
    assert a["workspacePath"] != b["workspacePath"]
    assert len(list(_agents_dir(project).iterdir())) == 2


def test_create_agent_duplicate_name_conflicts(client, auth_header, project):
    _create(client, auth_header, project, name="dup")
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "dup", "description": "", "system_prompt": ""},
        headers=auth_header,
    )
    assert r.json()["ok"] is False
    assert "已存在" in r.json()["message"]
    # 冲突时不留下多余目录
    assert len(list(_agents_dir(project).iterdir())) == 1


def test_create_agent_missing_name_rejected(client, auth_header, project):
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"description": "", "system_prompt": ""},
        headers=auth_header,
    )
    assert r.json()["ok"] is False


def test_create_agent_blank_name_rejected(client, auth_header, project):
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "   ", "description": "", "system_prompt": ""},
        headers=auth_header,
    )
    assert r.json()["ok"] is False
    assert not _agents_dir(project).exists()


def test_create_agent_too_long_name_rejected(client, auth_header, project):
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "x" * 101, "description": "", "system_prompt": ""},
        headers=auth_header,
    )
    assert r.json()["ok"] is False


# ---------- 详情 ----------

def test_get_agent_returns_detail(client, auth_header, project):
    data = _create(client, auth_header, project, name="viewer", system_prompt="提示词内容")
    r = client.get(f"{BASE}/{data['id']}", params={"projectId": project["id"]}, headers=auth_header)
    assert r.json()["ok"] is True
    assert r.json()["data"]["name"] == "viewer"
    assert r.json()["data"]["systemPrompt"] == "提示词内容"


def test_get_missing_agent_returns_404(client, auth_header, project):
    r = client.get(f"{BASE}/not-exist", params={"projectId": project["id"]}, headers=auth_header)
    assert r.status_code == 404
    assert r.json()["ok"] is False


# ---------- 编辑 ----------

def test_update_agent_writes_back_to_db(client, auth_header, project):
    data = _create(client, auth_header, project, name="editable")
    r = client.put(
        f"{BASE}/{data['id']}",
        params={"projectId": project["id"]},
        json={"name": "editable", "description": "新说明", "system_prompt": "新的提示词"},
        headers=auth_header,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["message"] == "已保存"

    row = [r for r in _db_rows() if r["id"] == data["id"]][0]
    assert row["description"] == "新说明"
    assert row["system_prompt"] == "新的提示词"


def test_update_agent_writes_binding_fields(client, auth_header, project):
    """编辑时绑定模型 / Skill / MCP 一起写回"""
    model_id = _make_model(name="gpt-4o")
    data = _create(client, auth_header, project, name="bound")

    r = client.put(
        f"{BASE}/{data['id']}",
        params={"projectId": project["id"]},
        json={
            "name": "bound",
            "description": "新",
            "system_prompt": "新提示词",
            "model": model_id,
            "skills": ["skill-a", "skill-b"],
            "mcp": ["mcp-a"],
        },
        headers=auth_header,
    )
    assert r.json()["ok"] is True, r.text

    row = [r for r in _db_rows() if r["id"] == data["id"]][0]
    assert row["model_id"] == model_id
    assert row["skills"] == '["skill-a", "skill-b"]'
    assert row["mcp_clients"] == '["mcp-a"]'
    assert row["description"] == "新"
    assert row["system_prompt"] == "新提示词"

    # 接口返回的绑定字段也要在
    out = r.json()["data"]
    assert out["model"] == model_id
    assert out["modelName"] == "gpt-4o"
    assert out["skills"] == ["skill-a", "skill-b"]
    assert out["mcp"] == ["mcp-a"]


def test_update_agent_omitting_bindings_preserves_them(client, auth_header, project):
    """不传绑定字段（None）→ 原样保留"""
    model_id = _make_model(name="gpt-4o")
    data = _create(client, auth_header, project, name="keep-bind")
    client.put(
        f"{BASE}/{data['id']}",
        params={"projectId": project["id"]},
        json={
            "name": "keep-bind", "description": "", "system_prompt": "",
            "model": model_id, "skills": ["skill-a"], "mcp": ["mcp-a"],
        },
        headers=auth_header,
    )

    r = client.put(
        f"{BASE}/{data['id']}",
        params={"projectId": project["id"]},
        json={"name": "keep-bind", "description": "只改说明"},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    out = r.json()["data"]
    assert out["model"] == model_id
    assert out["skills"] == ["skill-a"]
    assert out["mcp"] == ["mcp-a"]


def test_update_agent_empty_bindings_unbind(client, auth_header, project):
    """传空串 / 空列表 → 解绑"""
    model_id = _make_model(name="gpt-4o")
    data = _create(client, auth_header, project, name="unbind")
    client.put(
        f"{BASE}/{data['id']}",
        params={"projectId": project["id"]},
        json={"name": "unbind", "description": "", "system_prompt": "",
              "model": model_id, "skills": ["skill-a"], "mcp": ["mcp-a"]},
        headers=auth_header,
    )

    r = client.put(
        f"{BASE}/{data['id']}",
        params={"projectId": project["id"]},
        json={"name": "unbind", "description": "", "system_prompt": "",
              "model": "", "skills": [], "mcp": []},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    out = r.json()["data"]
    assert out["model"] == ""
    assert out["modelName"] == ""
    assert out["skills"] == []
    assert out["mcp"] == []


def test_create_agent_with_bindings(client, auth_header, project):
    """新增时就能带上绑定项"""
    model_id = _make_model(name="gpt-4o")
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={
            "name": "接口智能体", "description": "跑接口测试", "system_prompt": "你是接口测试助手",
            "model": model_id, "skills": ["skill-a", "skill-b"], "mcp": ["mcp-a"],
        },
        headers=auth_header,
    )
    assert r.json()["ok"] is True, r.text
    out = r.json()["data"]
    assert out["model"] == model_id
    assert out["modelName"] == "gpt-4o"
    assert out["skills"] == ["skill-a", "skill-b"]
    assert out["mcp"] == ["mcp-a"]

    row = [r for r in _db_rows() if r["id"] == out["id"]][0]
    assert row["model_id"] == model_id
    assert row["skills"] == '["skill-a", "skill-b"]'
    assert row["mcp_clients"] == '["mcp-a"]'


def test_create_agent_unknown_model_rejected(client, auth_header, project):
    """绑定一个不存在的模型 → 拒绝，且不留目录"""
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "坏模型", "description": "", "system_prompt": "", "model": "m-not-exist"},
        headers=auth_header,
    )
    assert r.json()["ok"] is False
    assert "模型" in r.json()["message"]
    assert not _agents_dir(project).exists()


def test_list_exposes_model_name(client, auth_header, project):
    """列表里能看到绑定的模型名"""
    model_id = _make_model(name="gpt-4o")
    _create(client, auth_header, project, name="with-model")

    items = client.get(BASE, params={"projectId": project["id"]}, headers=auth_header).json()["data"]
    assert items[0]["model"] == ""
    assert items[0]["modelName"] == ""

    # 绑上模型后再看
    agent_id = items[0]["id"]
    client.put(
        f"{BASE}/{agent_id}",
        params={"projectId": project["id"]},
        json={"name": "with-model", "description": "", "system_prompt": "", "model": model_id},
        headers=auth_header,
    )
    items = client.get(BASE, params={"projectId": project["id"]}, headers=auth_header).json()["data"]
    assert items[0]["model"] == model_id
    assert items[0]["modelName"] == "gpt-4o"


def test_model_deleted_leaves_model_name_empty(client, auth_header, project):
    """绑定的模型被删了 → 列表照常显示，模型名为空"""
    model_id = _make_model(name="gpt-4o")
    data = _create(client, auth_header, project, name="dangling")
    client.put(
        f"{BASE}/{data['id']}",
        params={"projectId": project["id"]},
        json={"name": "dangling", "description": "", "system_prompt": "", "model": model_id},
        headers=auth_header,
    )
    db = SessionLocal()
    try:
        db.execute(text("DELETE FROM models WHERE id = :i"), {"i": model_id})
        db.commit()
    finally:
        db.close()

    items = client.get(BASE, params={"projectId": project["id"]}, headers=auth_header).json()["data"]
    assert items[0]["model"] == model_id
    assert items[0]["modelName"] == ""


def test_bind_names_are_deduped_and_trimmed(client, auth_header, project):
    """绑定的 Skill / MCP 名称会去空白、去重"""
    data = _create(client, auth_header, project, name="clean")
    r = client.put(
        f"{BASE}/{data['id']}",
        params={"projectId": project["id"]},
        json={
            "name": "clean", "description": "", "system_prompt": "",
            "skills": [" skill-a ", "skill-a", "", "skill-b"],
            "mcp": [" mcp-a ", "mcp-a"],
        },
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    out = r.json()["data"]
    assert out["skills"] == ["skill-a", "skill-b"]
    assert out["mcp"] == ["mcp-a"]


def test_update_agent_updates_timestamp(client, auth_header, project):
    data = _create(client, auth_header, project, name="ts")
    before = client.get(
        f"{BASE}/{data['id']}", params={"projectId": project["id"]}, headers=auth_header
    ).json()["data"]["updatedAt"]

    client.put(
        f"{BASE}/{data['id']}",
        params={"projectId": project["id"]},
        json={"name": "ts", "description": "x", "system_prompt": "y"},
        headers=auth_header,
    )
    after = client.get(
        f"{BASE}/{data['id']}", params={"projectId": project["id"]}, headers=auth_header
    ).json()["data"]["updatedAt"]
    assert after >= before


def test_update_agent_rename_keeps_workspace_dir(client, auth_header, project):
    """改名只改 DB 里的 name，工作空间目录不动"""
    data = _create(client, auth_header, project, name="old-name")
    old_dir = _agents_dir(project) / Path(data["workspacePath"]).name
    assert old_dir.is_dir()

    r = client.put(
        f"{BASE}/{data['id']}",
        params={"projectId": project["id"]},
        json={"name": "new-name", "description": "说明", "system_prompt": "提示"},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    assert r.json()["data"]["name"] == "new-name"

    # 目录没变，记录的 id 没变
    assert old_dir.is_dir()
    assert len(list(_agents_dir(project).iterdir())) == 1
    row = [x for x in _db_rows() if x["id"] == data["id"]][0]
    assert row["name"] == "new-name"
    assert row["workspace_path"] == data["workspacePath"]

    # 列表里也是新名字
    items = client.get(BASE, params={"projectId": project["id"]}, headers=auth_header).json()["data"]
    assert [i["name"] for i in items] == ["new-name"]


def test_update_agent_rename_to_existing_conflicts(client, auth_header, project):
    a = _create(client, auth_header, project, name="a")
    _create(client, auth_header, project, name="b")
    r = client.put(
        f"{BASE}/{a['id']}",
        params={"projectId": project["id"]},
        json={"name": "b", "description": "", "system_prompt": ""},
        headers=auth_header,
    )
    assert r.json()["ok"] is False
    assert "已存在" in r.json()["message"]
    # 原记录没被动
    row = [x for x in _db_rows() if x["id"] == a["id"]][0]
    assert row["name"] == "a"


def test_update_missing_agent_returns_404(client, auth_header, project):
    r = client.put(
        f"{BASE}/not-exist",
        params={"projectId": project["id"]},
        json={"name": "not-exist", "description": "", "system_prompt": ""},
        headers=auth_header,
    )
    assert r.status_code == 404
    assert r.json()["ok"] is False


def test_update_agent_blank_name_rejected(client, auth_header, project):
    data = _create(client, auth_header, project, name="editable")
    r = client.put(
        f"{BASE}/{data['id']}",
        params={"projectId": project["id"]},
        json={"name": "   ", "description": "", "system_prompt": ""},
        headers=auth_header,
    )
    assert r.json()["ok"] is False
    # 名字没被改坏
    row = [x for x in _db_rows() if x["id"] == data["id"]][0]
    assert row["name"] == "editable"


# ---------- 删除 ----------

def test_delete_agent_removes_row_and_dir(client, auth_header, project):
    data = _create(client, auth_header, project, name="to-delete")
    agent_dir = _agents_dir(project) / Path(data["workspacePath"]).name
    assert agent_dir.is_dir()

    r = client.delete(
        f"{BASE}/{data['id']}", params={"projectId": project["id"]}, headers=auth_header
    )
    assert r.json()["ok"] is True

    # 记录没了
    assert [x for x in _db_rows() if x["id"] == data["id"]] == []
    # 目录也没了
    assert not agent_dir.exists()
    items = client.get(BASE, params={"projectId": project["id"]}, headers=auth_header).json()["data"]
    assert items == []


def test_delete_missing_agent_returns_404(client, auth_header, project):
    r = client.delete(
        f"{BASE}/not-exist", params={"projectId": project["id"]}, headers=auth_header
    )
    assert r.status_code == 404
    assert r.json()["ok"] is False


# ---------- 项目隔离 ----------

def test_agents_are_isolated_per_project(client, auth_header, tmp_path):
    ws_a = tmp_path / "a"
    ws_b = tmp_path / "b"
    ws_a.mkdir()
    ws_b.mkdir()

    def _mk(name, ws):
        r = client.post(
            "/api/projects",
            json={"name": name, "workspace_path": str(ws)},
            headers=auth_header,
        )
        return r.json()["data"]["id"]

    pid_a = _mk("项目A", ws_a)
    pid_b = _mk("项目B", ws_b)

    client.post(
        BASE, params={"projectId": pid_a},
        json={"name": "only-a", "description": "", "system_prompt": ""},
        headers=auth_header,
    )

    items_a = client.get(BASE, params={"projectId": pid_a}, headers=auth_header).json()["data"]
    items_b = client.get(BASE, params={"projectId": pid_b}, headers=auth_header).json()["data"]
    assert [i["name"] for i in items_a] == ["only-a"]
    assert items_b == []
    assert len(list((ws_a / ".aiqe" / "agents").iterdir())) == 1
    assert not (ws_b / ".aiqe" / "agents").exists()


def test_cross_project_access_returns_404(client, auth_header, tmp_path):
    """拿 A 项目的智能体 id 去 B 项目访问 → 404"""
    ws_a = tmp_path / "a"
    ws_b = tmp_path / "b"
    ws_a.mkdir()
    ws_b.mkdir()

    def _mk(name, ws):
        r = client.post(
            "/api/projects",
            json={"name": name, "workspace_path": str(ws)},
            headers=auth_header,
        )
        return r.json()["data"]["id"]

    pid_a = _mk("项目A", ws_a)
    pid_b = _mk("项目B", ws_b)

    created = client.post(
        BASE, params={"projectId": pid_a},
        json={"name": "only-a", "description": "", "system_prompt": ""},
        headers=auth_header,
    ).json()["data"]

    assert client.get(
        f"{BASE}/{created['id']}", params={"projectId": pid_b}, headers=auth_header
    ).status_code == 404
    assert client.put(
        f"{BASE}/{created['id']}", params={"projectId": pid_b},
        json={"name": "hacked"}, headers=auth_header,
    ).status_code == 404
    assert client.delete(
        f"{BASE}/{created['id']}", params={"projectId": pid_b}, headers=auth_header
    ).status_code == 404

    # 原记录还在
    assert client.get(
        f"{BASE}/{created['id']}", params={"projectId": pid_a}, headers=auth_header
    ).json()["ok"] is True


# ---------- 路径安全 ----------

def test_resolve_agent_dir_rejects_path_traversal():
    """workspace_path 越界 → 拒绝，不允许读写 .aiqe/agents 之外的目录"""
    from app.core.exceptions import BizException
    from app.modules.agent_center._paths import resolve_agent_dir

    ws = str(Path("C:/tmp/ws").resolve())
    assert resolve_agent_dir(ws, ".aiqe/agents/agent_1").name == "agent_1"
    with pytest.raises(BizException):
        resolve_agent_dir(ws, "../evil")
    with pytest.raises(BizException):
        resolve_agent_dir(ws, ".aiqe/agents/../../evil")
    with pytest.raises(BizException):
        resolve_agent_dir(ws, "")


def test_delete_ignores_tampered_workspace_path(client, auth_header, project):
    """DB 里的 workspace_path 被改坏 → 记录删得掉，但不会误删目录外的文件"""
    data = _create(client, auth_header, project, name="tampered")
    # "../keep-me.txt" 相对项目工作空间 → 指向工作空间**外面**的那个文件
    outside = project["workspace"].parent / "keep-me.txt"
    outside.write_text("别删我", encoding="utf-8")
    _db_update(data["id"], workspace_path="../keep-me.txt")

    r = client.delete(
        f"{BASE}/{data['id']}", params={"projectId": project["id"]}, headers=auth_header
    )
    assert r.json()["ok"] is True
    assert outside.exists()
