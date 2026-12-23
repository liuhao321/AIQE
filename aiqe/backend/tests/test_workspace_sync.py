from pathlib import Path
from app.modules.record_center.browser import Capture, api_event, compact
from app.modules.workspace.versions import disk


def test_external_edits_and_revisions(client, auth_header, tmp_path):
    pid = client.post(
        "/api/projects", headers=auth_header, json={"name": "qa"}
    ).json()["data"]["id"]
    tmp_path = tmp_path / "qa"
    base = f"/api/workspaces/{pid}"
    opts = {"headers": auth_header, "params": {"projectId": pid}}
    url = "/api/requirements"
    doc = client.post(url, **opts, json={"title": "旧需求"}).json()["data"]
    rel = "AI-需求管理/" + doc["id"] + ".yaml"
    path = tmp_path / rel
    original = disk(path)

    def diff():
        return client.get(base + "/difference", params={"path": rel}, headers=auth_header).json()["data"]

    def sync(data):
        return client.post(base + "/sync", json=data, headers=auth_header)

    def latest():
        return client.get(url, **opts).json()["data"]["items"][0]

    path.write_text(original.replace("旧需求", "变更"), encoding="utf-8")
    assert latest()["title"] == "旧需求"
    r = client.put(url + "/" + doc["id"], **opts, json={"version": doc["version"], "title": "页面修改"})
    assert r.status_code == 409
    before = diff()
    assert any("变更" in line for line in before["lines"])
    path.write_text(original.replace("旧需求", "最终需求"), encoding="utf-8")
    assert sync(before).status_code == 409
    assert sync(diff()).json()["ok"]
    assert latest()["title"] == "最终需求" and latest()["version"] != doc["version"]
    path.unlink()
    assert latest()["title"] == "最终需求"
    assert sync({**diff(), "restore": True}).json()["ok"]
    assert "最终需求" in disk(path)
    assert client.get(base + "/changes", headers=auth_header).json()["data"]["pending"] == []
    assert (
        client.get(
            base + "/difference", params={"path": "AI-环境变量/default/env_var.yaml"}, headers=auth_header
        ).status_code
        == 400
    )


def test_browser_recording_summary(client, auth_header, tmp_path):
    pid = client.post(
        "/api/projects", headers=auth_header, json={"name": "qa"}
    ).json()["data"]["id"]
    tmp_path = tmp_path / "qa"
    rec = Capture((pid, "u001"), str(tmp_path), "车辆查询", "default")
    rec.add(dict(kind="点击", label="查询"))
    rec.add(api_event("https://example.test/api/vehicle/12345?sample=private", "GET", 200))
    rec.state = "已完成"
    rec.save()
    r = client.get("/api/browser-recordings", params={"projectId": pid}, headers=auth_header)
    assert r.json()["data"]["items"][0]["summary"] == "点击 查询\nGET /api/vehicle/{id} → 200"
    assert "private" not in r.text and "example.test" not in r.text
    assert api_event("https://example.test/api", "OPTIONS", 204) is None
