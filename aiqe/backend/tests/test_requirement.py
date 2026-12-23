def create(client, headers, path, name):
    return client.post("/api/projects", headers=headers, json={
        "name": name,
    }).json()


def test_project_scoped_workflow(client, auth_header, tmp_path):
    ids = []
    for name in ("Alpha", "Beta"):
        root = tmp_path / name
        project = create(client, auth_header, root, name)
        assert project["ok"]
        pid = project["data"]["id"]
        ids.append(pid)
        assert (root / "AI-需求管理").is_dir()
        (root / "AI-需求管理").rmdir()
        url = f"/api/workspaces/{pid}/init"
        assert "AI-需求管理" in client.post(url, headers=auth_header).json()["data"]["created"]
        path = root / "AI-测试用例" / "样例.md"
        path.write_text("keep")
        assert client.post(url, headers=auth_header).json()["data"]["created"] == []
        assert path.read_text() == "keep"
        r = client.post("/api/env-vars", params={"projectId": pid, "env": "default"},
                        headers=auth_header, json={"key": "SITE", "value": name})
        assert r.json()["ok"]
    a, b = ids
    for pid, expected in zip(ids, ("Alpha", "Beta")):
        r = client.get("/api/env-vars", params={"projectId": pid, "env": "default"}, headers=auth_header)
        assert [x["value"] for x in r.json()["data"] if x["key"] == "SITE"] == [expected]

    url = "/api/requirements"
    body = {"title": "登录", "acceptance": "显示工作台", "priority": "P0"}
    item = client.post(url, params={"projectId": a}, headers=auth_header, json=body).json()["data"]
    assert client.get(url, params={"projectId": b}, headers=auth_header).json()["data"]["items"] == []
    assert client.get(url, params={"projectId": a}, headers=auth_header).json()["data"]["items"] == [item]
    body.update(status="archived", version=item["version"])
    path = url + "/" + item["id"]
    assert not client.put(path, params={"projectId": b}, headers=auth_header, json=body).json()["ok"]
    assert client.put(path, params={"projectId": a}, headers=auth_header, json=body).json()["data"]["status"] == "archived"
    assert not client.put(path, params={"projectId": a}, headers=auth_header, json=body).json()["ok"]
    assert not client.get(url, params={"projectId": a}).json()["ok"]
    assert not client.get(url, headers=auth_header).json()["ok"]


def test_uninitialized_sibling_never_inherits_workspace(client, auth_header, tmp_path):
    (tmp_path / "车辆测试一").mkdir()
    target = tmp_path / "车辆测试二"
    p = create(client, auth_header, target, "车辆测试二")["data"]
    assert p["workspacePath"] == str(target)
    assert client.get(f"/api/workspaces/{p['id']}/scan", headers=auth_header).json()["data"]["exists"]


def test_deleted_project_data_not_reused(client, auth_header, tmp_path):
    root = tmp_path / "First"
    project = create(client, auth_header, root, "First")["data"]
    pid = project["id"]
    client.post(f"/api/workspaces/{pid}/init", headers=auth_header)
    assert client.delete(f"/api/projects/{pid}", headers=auth_header).json()["ok"]
    assert not create(client, auth_header, root, "First")["ok"]
    assert create(client, auth_header, tmp_path / "Second", "Second")["ok"]


def test_project_directories_must_be_independent(client, auth_header, tmp_path):
    root = tmp_path / "one"
    assert create(client, auth_header, root, "one")["ok"]
    for index, path in enumerate([root, root / "inner", tmp_path]):
        r = client.post("/api/projects", headers=auth_header,
                        json={"name": f"collision-{index}", "workspace_path": str(path)})
        assert not r.json().get("ok")
    other = create(client, auth_header, tmp_path / "two", "two")["data"]
    r = client.put("/api/projects/" + other["id"], headers=auth_header, json={"workspace_path": str(root)})
    assert not r.json().get("ok")
    assert other["workspaceLabel"] == "workspace/two"
