"""项目列表和环境页面的工作流回归。"""
from pathlib import Path


def test_switch_default_project(client, auth_header, tmp_path):
    base = "/api/projects"
    def add(name):
        result = client.post(base, headers=auth_header, json={"name":name})
        return result.json()["data"]["id"]
    first, second = add("Alpha"), add("Beta")
    def prefer(pid):
        return client.post(f"{base}/{pid}/set-default", headers=auth_header).json()
    for pid in [first, second, second]:
        assert prefer(pid)["ok"]
        rows = client.get(base, headers=auth_header).json()["data"]
        assert [p["id"] for p in rows if p["isDefault"]] == [pid]
        assert rows[0]["id"] == pid
    assert not prefer("missing")["ok"]
    assert not client.delete(f"{base}/{second}", headers=auth_header).json()["ok"]
    renamed = client.put(f"{base}/{second}", headers=auth_header, json={"name":"New Beta"}).json()
    assert renamed["ok"] and renamed["data"]["isDefault"]
    assert Path(renamed["data"]["workspacePath"]) == tmp_path / "Beta"
    assert client.delete(f"{base}/{first}", headers=auth_header).json()["ok"]
    assert not prefer(first)["ok"]
    assert client.post(base + "/ensure-default",headers=auth_header).json()["data"]["id"] == second


def test_current_project_environment_values(client, auth_header, tmp_path):
    def add(name):
        project = client.post("/api/projects", headers=auth_header, json={"name":name})
        return {"headers":auth_header,"params":{"projectId":project.json()["data"]["id"]}}
    a,b = add("ProjectA"),add("ProjectB")
    root = "/api/environments"
    env = {"key":"stage","name":"Staging"}
    for project in (a,b):
        assert client.post(root,**project,json=env).json()["ok"]
    assert client.put(root+"/stage",**a,json={"name":"Preview"}).json()["ok"]
    assert client.post(root+"/stage/set-default",**a).json()["ok"]
    assert [e["name"] for e in client.get(root,**a).json()["data"] if e["isDefault"]] == ["Preview"]
    assert [e["key"] for e in client.get(root,**b).json()["data"] if e["isDefault"]] == ["default"]
    def scope(project,key):
        return dict(headers=auth_header,params={**project["params"],"env":key})
    path="/api/env-vars"
    assert client.post(path,**scope(a,"stage"),json={"key":"FOO","value":"demo"}).json()["ok"]
    assert client.get(path,**scope(a,"default")).json()["data"][0]["value"] == ""
    assert client.get(path,**scope(b,"stage")).json()["data"] == []
    assert client.put(path+"/FOO",**scope(a,"stage"),json={"value":"v2"}).json()["data"][0]["value"] == "v2"
    assert client.delete(path+"/FOO",**scope(a,"stage")).json()["ok"]
    assert client.get(path,**scope(a,"stage")).json()["data"] == []

