import json
from sqlalchemy import text
from app.db.session import SessionLocal
from .test_studio import api, fixture
from .test_project_team import login
from .test_chat import _parse_sse
from .test_chat_permission import ToolCallingChatModel


def test_scenario_permissions(client, auth_header, api):
    other = login(client)
    url = "/api/studio/" + api.pid
    assert client.get(url + "/overview", headers=other).status_code == 403
    path = f"/api/projects/{api.pid}/members"
    for role in ["只读", "测试人员"]:
        assert client.put(path, json=dict(username="collab", role=role), headers=auth_header).json()["ok"]
        assert client.get(url + "/overview", headers=other).json()["ok"]
        assert client.put(url + "/assets/node", headers=other, json={"name": "win"}).status_code == 403
        assert client.get(url + "/events", headers=other).status_code == 403
        if role == "只读":
            assert (
                client.put(
                    url + "/assets/element", headers=other, json={"name": "x", "selector": "b"}
                ).status_code
                == 403
            )
    site = api(
        "PUT",
        "/assets/site",
        dict(name="restricted", base="http://localhost", environment="default", managersOnly=True),
    )
    sc = fixture(api)
    body = dict(scenario=sc["id"], environment="default")
    assert client.post(url + "/runs", headers=other, json=body).status_code == 403
    assert (
        client.get(
            "/api/database-query/config",
            params=dict(projectId=api.pid, env="default", driver="mysql"),
            headers=other,
        ).status_code
        == 403
    )
    api("PUT", "/assets/site", {**site, "managersOnly": False})
    assert client.post(url + "/runs", headers=other, json=body).json()["ok"]


def test_playbook(api, client, auth_header, tmp_path, monkeypatch):
    from app.modules.chat import service

    (tmp_path / "Studio" / "AI-知识库" / "示例材料").mkdir(parents=True, exist_ok=True)
    assert "示例材料" in api("GET", "/resources")["folders"]
    for name in ("分析", "需求分析"):
        api("PUT", "/assets/playbook", dict(name=name, keywords=[name], folders=["示例材料"]))
    model = ToolCallingChatModel(scripts=["ok"], stream=True)
    monkeypatch.setattr(service, "build_model", lambda **kwargs: model)
    response = client.post(
        "/api/chat/stream", headers=auth_header, json={"project_id": api.pid, "message": "需求分析"}
    )
    events = _parse_sse(response.text)
    assert events[0]["resources"] == ["规则 · 需求分析", "知识库 · 示例材料"], events
    assert events[-1]["type"] == "done"


def test_run_report(api, tmp_path):
    scene = fixture(api)
    run = api("POST", "/runs", dict(scenario=scene["id"], environment="default"))
    out = api("POST", "/runs/" + run["id"] + "/archive")
    data = json.loads((tmp_path / "Studio" / out["path"]).read_text(encoding="utf8"))
    assert data["state"] == "failed" and len(data["attempts"]) == 2
    assert "snapshot" not in data


def test_remote_cancel(api):
    scene = fixture(api)
    node = api("PUT", "/assets/node", dict(name="desktop"))
    path = "/workers/" + node["id"]
    run = api("POST", "/runs", dict(scenario=scene["id"], environment="default", runner=node["id"]))
    job = api("POST", path + "/pull")
    api("POST", "/runs/" + run["id"] + "/cancel")
    receipt = dict(id=run["id"], lease=job["lease"])
    assert not api("POST", path + "/heartbeat", receipt)
    api("POST", path + "/finish", receipt, True)
