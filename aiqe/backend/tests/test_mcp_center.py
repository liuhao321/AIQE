"""mcp_center 模块测试：MCP 的列表 / 新增 / 删除 / 查看

覆盖：
- 列表（空 / 有数据）、鉴权、参数校验
- 新增（表单 command / 表单 http / JSON 模式）：文件真的建出来、内容正确
- 新增：重名冲突、非法名拒绝、非法 JSON 拒绝
- 删除：文件真的删掉、不存在返回 404
- 项目隔离：两个项目各自看到自己的 MCP
- 坏文件（非法 JSON）不拖垮列表
"""
import json
from pathlib import Path

import pytest

BASE = "/api/mcps"


@pytest.fixture
def project(client, auth_header, tmp_path):
    """建一个测试项目，工作空间指向 tmp_path"""
    ws = tmp_path / "ws"
    ws.mkdir()
    r = client.post(
        "/api/projects",
        json={"name": "MCP测试项目", "workspace_path": str(ws)},
        headers=auth_header,
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    return {"id": data["id"], "workspace": ws}


def _mcp_dir(project) -> Path:
    return project["workspace"] / ".aiqe" / "mcp"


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


# ---------- 新增：表单模式 ----------

def test_create_mcp_form_command_creates_file(client, auth_header, project):
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={
            "name": "example-server",
            "mode": "form",
            "type": "command",
            "command": "npx -y mcp-server-example",
            "env": {"ROOT": "D:/tmp"},
            "description": "示例 MCP 服务",
        },
        headers=auth_header,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["message"] == "创建成功"
    data = body["data"]
    assert data["name"] == "example-server"
    assert data["type"] == "command"
    assert data["description"] == "示例 MCP 服务"
    assert data["updatedAt"] > 0
    assert data["path"] == ".aiqe/mcp/example-server.json"
    assert data["fileName"] == "example-server.json"

    # 文件真的出现了
    f = _mcp_dir(project) / "example-server.json"
    assert f.is_file()

    # 内容符合 mcp.json 约定
    cfg = json.loads(f.read_text(encoding="utf-8"))
    server = cfg["mcpServers"]["example-server"]
    assert server["command"] == "npx"
    assert server["args"] == ["-y", "mcp-server-example"]
    assert server["env"] == {"ROOT": "D:/tmp"}
    assert server["description"] == "示例 MCP 服务"


def test_create_mcp_form_http_uses_url_and_headers(client, auth_header, project):
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={
            "name": "remote-mcp",
            "mode": "form",
            "type": "http",
            "command": "http://127.0.0.1:3000/mcp",
            "env": {"Authorization": "Bearer xxx"},
            "description": "远端 MCP",
        },
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    assert r.json()["data"]["type"] == "http"

    f = _mcp_dir(project) / "remote-mcp.json"
    server = json.loads(f.read_text(encoding="utf-8"))["mcpServers"]["remote-mcp"]
    assert server["url"] == "http://127.0.0.1:3000/mcp"
    assert server["headers"] == {"Authorization": "Bearer xxx"}
    assert "command" not in server
    assert "env" not in server


def test_create_mcp_form_without_env_omits_env_key(client, auth_header, project):
    """键值对为空 → 不写 env / headers 字段"""
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "bare", "mode": "form", "type": "command", "command": "node server.js"},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    server = json.loads(
        (_mcp_dir(project) / "bare.json").read_text(encoding="utf-8")
    )["mcpServers"]["bare"]
    assert server == {"command": "node", "args": ["server.js"]}


def test_create_mcp_appears_in_list(client, auth_header, project):
    client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "listed", "mode": "form", "type": "command", "command": "npx"},
        headers=auth_header,
    )
    items = client.get(BASE, params={"projectId": project["id"]}, headers=auth_header).json()["data"]
    assert len(items) == 1
    assert items[0]["name"] == "listed"
    assert items[0]["type"] == "command"


def test_create_mcp_strips_json_suffix_from_name(client, auth_header, project):
    """名称带了 .json 后缀 → 自动去掉，不生成 foo.json.json"""
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "suffixed.json", "mode": "form", "type": "command", "command": "npx"},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    assert r.json()["data"]["name"] == "suffixed"
    assert (_mcp_dir(project) / "suffixed.json").is_file()


def test_create_mcp_duplicate_name_conflicts(client, auth_header, project):
    payload = {"name": "dup", "mode": "form", "type": "command", "command": "npx"}
    client.post(BASE, params={"projectId": project["id"]}, json=payload, headers=auth_header)
    r = client.post(BASE, params={"projectId": project["id"]}, json=payload, headers=auth_header)
    assert r.json()["ok"] is False
    assert "已存在" in r.json()["message"]


@pytest.mark.parametrize("bad_name", ["../evil", "a/b", "a\\b", ".", "..", "a:b", "a*b"])
def test_create_mcp_invalid_name_rejected(client, auth_header, project, bad_name):
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": bad_name, "mode": "form", "type": "command", "command": "npx"},
        headers=auth_header,
    )
    assert r.json()["ok"] is False


def test_create_mcp_missing_name_rejected(client, auth_header, project):
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"mode": "form", "type": "command", "command": "npx"},
        headers=auth_header,
    )
    assert r.json()["ok"] is False


def test_create_mcp_missing_command_rejected(client, auth_header, project):
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "no-cmd", "mode": "form", "type": "command", "command": ""},
        headers=auth_header,
    )
    assert r.json()["ok"] is False
    assert "启动命令" in r.json()["message"]


def test_create_mcp_invalid_type_rejected(client, auth_header, project):
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "weird", "mode": "form", "type": "grpc", "command": "x"},
        headers=auth_header,
    )
    assert r.json()["ok"] is False


# ---------- 新增：JSON 模式 ----------

def test_create_mcp_json_mode_writes_verbatim(client, auth_header, project):
    content = json.dumps(
        {"mcpServers": {"example-server": {"command": "npx", "args": ["-y", "mcp-server-example"]}}},
        indent=2,
    )
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "json-mcp", "mode": "json", "content": content},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    assert r.json()["data"]["type"] == "command"

    f = _mcp_dir(project) / "json-mcp.json"
    assert f.is_file()
    server = json.loads(f.read_text(encoding="utf-8"))["mcpServers"]["json-mcp"]
    assert server["command"] == "npx"
    assert server["args"] == ["-y", "mcp-server-example"]


def test_create_mcp_json_mode_normalizes_server_key_to_name(client, auth_header, project):
    """JSON 里写的 key 会被统一改成文件名（文件名即身份）"""
    content = json.dumps({"mcpServers": {"other-name": {"command": "npx"}}})
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "renamed", "mode": "json", "content": content},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    cfg = json.loads((_mcp_dir(project) / "renamed.json").read_text(encoding="utf-8"))
    assert list(cfg["mcpServers"].keys()) == ["renamed"]


def test_create_mcp_json_mode_accepts_flat_config(client, auth_header, project):
    """根节点自带 command / url 的扁平写法 → 自动包一层 mcpServers"""
    content = json.dumps({"url": "http://127.0.0.1:3000/mcp"})
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "flat", "mode": "json", "content": content},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    assert r.json()["data"]["type"] == "http"
    cfg = json.loads((_mcp_dir(project) / "flat.json").read_text(encoding="utf-8"))
    assert cfg["mcpServers"]["flat"]["url"] == "http://127.0.0.1:3000/mcp"


def test_create_mcp_invalid_json_rejected(client, auth_header, project):
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "broken", "mode": "json", "content": "{ not json "},
        headers=auth_header,
    )
    assert r.json()["ok"] is False
    assert "JSON" in r.json()["message"]
    assert not (_mcp_dir(project) / "broken.json").exists()


def test_create_mcp_json_without_mcp_servers_rejected(client, auth_header, project):
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "empty", "mode": "json", "content": json.dumps({"foo": "bar"})},
        headers=auth_header,
    )
    assert r.json()["ok"] is False


def test_create_mcp_json_with_multiple_servers_rejected(client, auth_header, project):
    content = json.dumps({"mcpServers": {"a": {"command": "x"}, "b": {"command": "y"}}})
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "multi", "mode": "json", "content": content},
        headers=auth_header,
    )
    assert r.json()["ok"] is False


# ---------- 查看 ----------

def test_get_mcp_returns_json_content(client, auth_header, project):
    client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "viewer", "mode": "form", "type": "command", "command": "npx -y srv"},
        headers=auth_header,
    )
    r = client.get(
        f"{BASE}/viewer", params={"projectId": project["id"]}, headers=auth_header
    )
    assert r.json()["ok"] is True
    data = r.json()["data"]
    assert data["name"] == "viewer"
    assert data["type"] == "command"
    assert "mcpServers" in data["content"]
    assert "viewer" in data["content"]


def test_get_missing_mcp_returns_404(client, auth_header, project):
    r = client.get(
        f"{BASE}/nope", params={"projectId": project["id"]}, headers=auth_header
    )
    assert r.status_code == 404
    assert r.json()["ok"] is False


# ---------- 删除 ----------

def test_delete_mcp_removes_file(client, auth_header, project):
    client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "to-delete", "mode": "form", "type": "command", "command": "npx"},
        headers=auth_header,
    )
    f = _mcp_dir(project) / "to-delete.json"
    assert f.is_file()

    r = client.delete(
        f"{BASE}/to-delete", params={"projectId": project["id"]}, headers=auth_header
    )
    assert r.json()["ok"] is True
    assert not f.exists()
    items = client.get(BASE, params={"projectId": project["id"]}, headers=auth_header).json()["data"]
    assert items == []


def test_delete_missing_mcp_returns_404(client, auth_header, project):
    r = client.delete(
        f"{BASE}/not-exist", params={"projectId": project["id"]}, headers=auth_header
    )
    assert r.status_code == 404
    assert r.json()["ok"] is False


# ---------- 项目隔离 ----------

def test_mcps_are_isolated_per_project(client, auth_header, tmp_path):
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
        json={"name": "only-a", "mode": "form", "type": "command", "command": "npx"},
        headers=auth_header,
    )

    items_a = client.get(BASE, params={"projectId": pid_a}, headers=auth_header).json()["data"]
    items_b = client.get(BASE, params={"projectId": pid_b}, headers=auth_header).json()["data"]
    assert [i["name"] for i in items_a] == ["only-a"]
    assert items_b == []
    assert (ws_a / ".aiqe" / "mcp" / "only-a.json").is_file()
    assert not (ws_b / ".aiqe" / "mcp" / "only-a.json").exists()


# ---------- 坏文件容错 ----------

def test_broken_json_file_still_listed(client, auth_header, project):
    """手工写坏 JSON 的文件也要出现在列表里（类型 unknown），别让整个列表挂掉"""
    d = _mcp_dir(project)
    d.mkdir(parents=True, exist_ok=True)
    (d / "broken.json").write_text("{ this is not json ", encoding="utf-8")

    items = client.get(BASE, params={"projectId": project["id"]}, headers=auth_header).json()["data"]
    assert len(items) == 1
    assert items[0]["name"] == "broken"
    assert items[0]["type"] == "unknown"


def test_non_json_files_are_ignored(client, auth_header, project):
    """目录里非 .json 的文件不当作 MCP"""
    d = _mcp_dir(project)
    d.mkdir(parents=True, exist_ok=True)
    (d / "notes.txt").write_text("hello", encoding="utf-8")
    (d / "real.json").write_text(
        json.dumps({"mcpServers": {"real": {"command": "npx"}}}), encoding="utf-8"
    )

    items = client.get(BASE, params={"projectId": project["id"]}, headers=auth_header).json()["data"]
    assert [i["name"] for i in items] == ["real"]


# ---------- 保存（编辑） ----------

def _create(client, auth_header, project, name="editable", **kw):
    payload = {"name": name, "mode": "form", "type": "command", "command": "npx -y srv"}
    payload.update(kw)
    r = client.post(BASE, params={"projectId": project["id"]}, json=payload, headers=auth_header)
    assert r.json()["ok"] is True, r.text
    return r.json()["data"]


def test_update_mcp_writes_back_to_file(client, auth_header, project):
    _create(client, auth_header, project, description="旧说明")
    r = client.put(
        f"{BASE}/editable",
        params={"projectId": project["id"]},
        json={"name": "editable", "type": "command", "command": "node server.js",
              "params": {"K": "V"}, "description": "新说明"},
        headers=auth_header,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["message"] == "已保存"

    cfg = json.loads(
        (_mcp_dir(project) / "editable.json").read_text(encoding="utf-8")
    )["mcpServers"]["editable"]
    assert cfg["command"] == "node"
    assert cfg["args"] == ["server.js"]
    assert cfg["env"] == {"K": "V"}
    assert cfg["description"] == "新说明"


def test_update_mcp_updates_timestamp(client, auth_header, project):
    _create(client, auth_header, project)
    before = client.get(
        f"{BASE}/editable", params={"projectId": project["id"]}, headers=auth_header
    ).json()["data"]["updatedAt"]

    client.put(
        f"{BASE}/editable",
        params={"projectId": project["id"]},
        json={"name": "editable", "type": "command", "command": "npx", "description": "x"},
        headers=auth_header,
    )
    after = client.get(
        f"{BASE}/editable", params={"projectId": project["id"]}, headers=auth_header
    ).json()["data"]["updatedAt"]
    assert after >= before


def test_update_mcp_switch_type_to_http(client, auth_header, project):
    _create(client, auth_header, project, env={"K": "V"})
    r = client.put(
        f"{BASE}/editable",
        params={"projectId": project["id"]},
        json={"name": "editable", "type": "http", "command": "http://127.0.0.1:3000/mcp",
              "params": {"Authorization": "Bearer t"}, "description": ""},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    assert r.json()["data"]["type"] == "http"

    cfg = json.loads(
        (_mcp_dir(project) / "editable.json").read_text(encoding="utf-8")
    )["mcpServers"]["editable"]
    assert cfg["url"] == "http://127.0.0.1:3000/mcp"
    assert cfg["headers"] == {"Authorization": "Bearer t"}
    # 旧类型的字段被清掉
    assert "command" not in cfg
    assert "args" not in cfg
    assert "env" not in cfg


def test_update_mcp_preserves_custom_fields(client, auth_header, project):
    """服务配置里非托管字段（timeout 等）保存时要留住"""
    d = _mcp_dir(project)
    d.mkdir(parents=True, exist_ok=True)
    (d / "custom.json").write_text(
        json.dumps({"mcpServers": {"custom": {
            "command": "node", "args": ["a.js"], "timeout": 30, "disabled": False}}}),
        encoding="utf-8",
    )
    r = client.put(
        f"{BASE}/custom",
        params={"projectId": project["id"]},
        json={"name": "custom", "type": "command", "command": "node a.js", "description": "d"},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    cfg = json.loads((d / "custom.json").read_text(encoding="utf-8"))["mcpServers"]["custom"]
    assert cfg["timeout"] == 30
    assert cfg["disabled"] is False
    assert cfg["description"] == "d"


def test_update_mcp_keeps_args_with_spaces_when_command_unchanged(client, auth_header, project):
    """命令没改时，args 里的空格参数要原样保留"""
    d = _mcp_dir(project)
    d.mkdir(parents=True, exist_ok=True)
    (d / "spaced.json").write_text(
        json.dumps({"mcpServers": {"spaced": {
            "command": "node", "args": ["--path", "C:/Program Files/x"]}}}),
        encoding="utf-8",
    )
    detail = client.get(
        f"{BASE}/spaced", params={"projectId": project["id"]}, headers=auth_header
    ).json()["data"]
    # 回显时 command + args 拼回一串
    assert detail["command"] == "node --path C:/Program Files/x"

    r = client.put(
        f"{BASE}/spaced",
        params={"projectId": project["id"]},
        json={"name": "spaced", "type": "command", "command": detail["command"], "description": "只改说明"},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    cfg = json.loads((d / "spaced.json").read_text(encoding="utf-8"))["mcpServers"]["spaced"]
    assert cfg["args"] == ["--path", "C:/Program Files/x"]


def test_update_mcp_rename_moves_file(client, auth_header, project):
    _create(client, auth_header, project, description="原说明")
    old_file = _mcp_dir(project) / "editable.json"
    assert old_file.is_file()

    r = client.put(
        f"{BASE}/editable",
        params={"projectId": project["id"]},
        json={"name": "renamed", "type": "command", "command": "npx -y srv", "description": "原说明"},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    assert r.json()["data"]["name"] == "renamed"

    # 旧文件没了，新文件在
    assert not old_file.exists()
    new_file = _mcp_dir(project) / "renamed.json"
    assert new_file.is_file()
    # 服务名也一起改了
    cfg = json.loads(new_file.read_text(encoding="utf-8"))
    assert list(cfg["mcpServers"].keys()) == ["renamed"]

    # 列表里也是新名字
    items = client.get(BASE, params={"projectId": project["id"]}, headers=auth_header).json()["data"]
    assert [i["name"] for i in items] == ["renamed"]


def test_update_mcp_rename_to_existing_conflicts(client, auth_header, project):
    _create(client, auth_header, project, name="a")
    _create(client, auth_header, project, name="b")
    r = client.put(
        f"{BASE}/a",
        params={"projectId": project["id"]},
        json={"name": "b", "type": "command", "command": "npx", "description": ""},
        headers=auth_header,
    )
    assert r.json()["ok"] is False
    assert "已存在" in r.json()["message"]
    # 原文件没被动
    assert (_mcp_dir(project) / "a.json").is_file()
    assert (_mcp_dir(project) / "b.json").is_file()


def test_update_missing_mcp_returns_404(client, auth_header, project):
    r = client.put(
        f"{BASE}/not-exist",
        params={"projectId": project["id"]},
        json={"name": "not-exist", "type": "command", "command": "npx", "description": ""},
        headers=auth_header,
    )
    assert r.status_code == 404
    assert r.json()["ok"] is False


def test_update_mcp_invalid_name_rejected(client, auth_header, project):
    _create(client, auth_header, project)
    r = client.put(
        f"{BASE}/editable",
        params={"projectId": project["id"]},
        json={"name": "../evil", "type": "command", "command": "npx", "description": ""},
        headers=auth_header,
    )
    assert r.json()["ok"] is False


def test_update_mcp_requires_command(client, auth_header, project):
    _create(client, auth_header, project)
    r = client.put(
        f"{BASE}/editable",
        params={"projectId": project["id"]},
        json={"name": "editable", "type": "command", "command": "", "description": ""},
        headers=auth_header,
    )
    assert r.json()["ok"] is False
    assert "启动命令" in r.json()["message"]


def test_update_broken_json_file_rejected(client, auth_header, project):
    """坏 JSON 的文件不能编辑（要提示用户，而不是写坏文件）"""
    d = _mcp_dir(project)
    d.mkdir(parents=True, exist_ok=True)
    (d / "broken.json").write_text("{ not json ", encoding="utf-8")
    r = client.put(
        f"{BASE}/broken",
        params={"projectId": project["id"]},
        json={"name": "broken", "type": "command", "command": "npx", "description": ""},
        headers=auth_header,
    )
    assert r.json()["ok"] is False
    assert "JSON" in r.json()["message"]
    # 原文件没被改坏
    assert (d / "broken.json").read_text(encoding="utf-8") == "{ not json "


# ---------- 统计 ----------

def test_stats_empty(client, auth_header, project):
    r = client.get(f"{BASE}/stats", params={"projectId": project["id"]}, headers=auth_header)
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["data"] == {"total": 0, "command": 0, "http": 0, "unknown": 0}


def test_stats_counts_by_type(client, auth_header, project):
    _create(client, auth_header, project, name="cmd-one")
    _create(client, auth_header, project, name="cmd-two")
    client.post(
        BASE, params={"projectId": project["id"]},
        json={"name": "web", "mode": "form", "type": "http", "command": "http://127.0.0.1:3000/mcp"},
        headers=auth_header,
    )
    data = client.get(f"{BASE}/stats", params={"projectId": project["id"]}, headers=auth_header).json()["data"]
    assert data["total"] == 3
    assert data["command"] == 2
    assert data["http"] == 1


def test_stats_route_not_treated_as_mcp_name(client, auth_header, project):
    """/stats 不能被 /{name} 抢走（否则会被当成名叫 stats 的 MCP）"""
    _create(client, auth_header, project, name="stats")
    r = client.get(f"{BASE}/stats", params={"projectId": project["id"]}, headers=auth_header)
    assert r.status_code == 200
    assert r.json()["data"]["total"] == 1


# ---------- service 层（不经过 HTTP） ----------

def test_build_config_from_form_splits_command():
    from app.modules.mcp_center.service import build_config_from_form

    cfg = build_config_from_form("demo", "command", "npx -y mcp-server-example", {"A": "B"}, "说明")
    server = cfg["mcpServers"]["demo"]
    assert server["command"] == "npx"
    assert server["args"] == ["-y", "mcp-server-example"]
    assert server["env"] == {"A": "B"}
    assert server["description"] == "说明"


def test_parse_json_content_rejects_non_object():
    from app.core.exceptions import BizException
    from app.modules.mcp_center.service import parse_json_content

    with pytest.raises(BizException):
        parse_json_content("[1, 2, 3]", "demo")


def test_detect_type_from_config():
    from app.modules.mcp_center.service import _detect_type

    assert _detect_type({"command": "npx"}) == "command"
    assert _detect_type({"url": "http://x"}) == "http"
    assert _detect_type({}) == "unknown"
