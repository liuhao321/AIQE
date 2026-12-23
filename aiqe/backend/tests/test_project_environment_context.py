def test_environment_copy_compare_and_plan(client, auth_header, tmp_path):
    row = client.post("/api/projects", headers=auth_header, json={
        "name": "stage"
    }).json()["data"]
    pid = row["id"]
    preview = client.get(f"/api/projects/{pid}/initialization", headers=auth_header).json()["data"]
    assert all(item["exists"] for item in preview)
    assert any(item["path"] == "AI-自动化测试用例" for item in preview)
    opts = {"headers": auth_header, "params": {"projectId": pid}}
    assert client.post("/api/env-vars", headers=auth_header, params={"projectId":pid, "env":"default"},
                       json={"key":"CITY","description":"区域","value":"demo-city"}).json()["ok"]
    assert client.post("/api/environments", **opts, json={
        "name":"Staging","key":"stage","copyStructureFrom":"default"
    }).json()["ok"]
    fields = client.get("/api/env-vars", headers=auth_header, params={"projectId":pid,"env":"stage"}).json()["data"]
    assert fields == [{"key":"CITY","description":"区域","value":""}]
    result = client.get("/api/environments/default/compare", headers=auth_header,
                        params={"projectId":pid,"other":"stage"})
    assert "demo-city" not in result.text
    assert result.json()["data"][0]["same"] is False
    plan = client.post("/api/automation-plans", **opts,
                       json={"name":"Staging 测试","environmentKey":"stage"}).json()["data"]
    assert client.post("/api/environments/default/set-default", **opts).json()["ok"]
    detail = client.get("/api/automation-plans/"+plan["id"], **opts).json()["data"]
    assert detail["environmentKey"]=="stage"
    assert not client.post("/api/automation-plans", **opts,
                          json={"name":"不可用","environmentKey":"absent"}).json()["ok"]
