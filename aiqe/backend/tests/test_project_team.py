from pathlib import Path


def login(client):
    account = {
        "username": "collab",
        "password": "sample123",
        "confirm": "sample123",
        "name": "同事",
        "phone": "",
    }
    assert client.post("/api/auth/register", json=account).json()["ok"]
    token = client.post("/api/auth/login", json=account).json()["data"]["token"]
    return {"Authorization": "Bearer " + token}


def test_membership_and_preferences(client, auth_header):
    other = login(client)
    url = "/api/projects"

    def add(name):
        return client.post(url, json={"name": name}, headers=auth_header).json()["data"]["id"]

    def projects(h):
        return client.get(url, headers=h).json()["data"]

    a, b = add("A"), add("B")
    assert projects(other) == []
    assert client.get("/api/workspaces/" + a + "/tree", headers=other).status_code == 403
    options = f"{url}/{a}/member-options"
    assert "collab" in {u["username"] for u in client.get(options, headers=auth_header).json()["data"]}
    for pid in (a, b):
        assert client.put(
            f"{url}/{pid}/members", headers=auth_header, json={"username": "collab", "role": "只读"}
        ).json()["ok"]
    assert "collab" not in {u["username"] for u in client.get(options, headers=auth_header).json()["data"]}
    assert client.get(options, headers=other).status_code == 403
    for pid, h in ((a, auth_header), (b, other)):
        assert client.post(f"{url}/{pid}/set-default", headers=h).json()["ok"]
    assert projects(other)[0]["id"] == b and projects(auth_header)[0]["id"] == a
    assert client.get("/api/workspaces/" + a + "/tree", headers=other).json()["ok"]
    assert (
        client.post(
            "/api/requirements", params={"projectId": a}, headers=other, json={"title": "业务"}
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/chat/stream", headers=other, json={"project_id": a, "message": "test"}
        ).status_code
        == 403
    )
    assert (
        client.put(
            f"{url}/{a}/members", headers=other, json={"username": "collab", "role": "管理员"}
        ).status_code
        == 403
    )
    uid = next(
        u["id"]
        for u in client.get(f"{url}/{b}/members", headers=auth_header).json()["data"]
        if u["username"] == "collab"
    )
    assert client.delete(f"{url}/{b}/members/{uid}", headers=auth_header).json()["ok"]
    assert [p["id"] for p in projects(other)] == [a]
    assert client.get("/api/requirements", params={"projectId": b}, headers=other).status_code == 403


def test_fixed_template_and_member_admin(client, auth_header, tmp_path):
    other = login(client)
    base = "/api/projects"
    for override in [{"template": "empty"}, {"initializeWorkspace": False}]:
        assert not client.post(base, json={"name":"custom", **override}, headers=auth_header).json().get("ok")
    row = client.post(base, json={"name":"demo"}, headers=other).json()["data"]
    url = base + "/" + row["id"]
    assert client.get(url + "/members", headers=other).json()["ok"]
    assert client.get(url + "/member-options", headers=other).status_code == 403
    assert client.put(url + "/members", headers=other, json={"username":"collab","role":"管理员"}).status_code == 403
    assert client.delete(url + "/members/u001", headers=other).status_code == 403
    assert client.post(url + "/initialize", headers=other, json={"apply":True}).json()["data"]["created"] == []
    assert not client.post(url + "/initialize", headers=other, json={"folders":["extra"]}).json().get("ok")


def test_managed_directory_is_stable(client, auth_header, tmp_path):
    from app.db.session import SessionLocal
    from sqlalchemy import text

    base = "/api/projects"
    for name in ("..", "a/b", "AUX", "a.", "a:b"):
        assert not client.post(base, json={"name": name}, headers=auth_header).json().get("ok")
    user = login(client)
    row = client.post(base, json={"name": "Alpha"}, headers=user).json()["data"]
    root = tmp_path / "Alpha"
    assert Path(row["workspacePath"]) == root and root.is_dir()
    with SessionLocal() as db:
        assert db.scalar(text("SELECT workspace_path FROM projects WHERE id=:id"), {"id": row["id"]}) == "Alpha"
    url = base + "/" + row["id"]
    for key in ("workspace_path", "workspacePath"):
        assert not client.put(url, json={key: "elsewhere"}, headers=auth_header).json().get("ok")
    renamed = client.put(url, json={"name": "Beta"}, headers=user).json()["data"]
    assert renamed["workspaceLabel"] == "workspace/Alpha"
    assert not (tmp_path / "Beta").exists()
