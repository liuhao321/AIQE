import json

from app.modules.requirement import design_ai


def test_ai_design_generates_and_case_tree(client, auth_header, monkeypatch):
    project = client.post("/api/projects", headers=auth_header, json={"name": "测试设计"}).json()["data"]
    pid = project["id"]
    params = {"projectId": pid}
    req = client.post("/api/requirements", params=params, headers=auth_header,
                      json={"title": "订单筛选", "description": "按状态筛选订单",
                            "acceptance": "默认显示全部订单"}).json()["data"]

    seen = []

    async def fake(config, item, emit=None):
        seen.append(item["title"])
        if emit:
            emit({"type": "preview", "data": {"summary": "覆盖筛选"}})
        return {"summary": "覆盖筛选", "cases": [
            {"title": "默认显示全部", "priority": "P1", "precondition": "已登录",
             "steps": "1. 打开订单列表", "expected": "显示全部订单"},
            {"title": "按已完成筛选", "priority": "P2", "precondition": "",
             "steps": "1. 选择已完成", "expected": "只剩已完成订单"}]}

    monkeypatch.setattr(design_ai, "generate", fake)
    res = client.post(f"/api/requirement-design/{pid}/{req['id']}?stream=true", headers=auth_header, json={})
    assert res.headers["content-type"].startswith("text/event-stream")
    events = [json.loads(line[6:]) for line in res.text.splitlines() if line.startswith("data: ")]
    assert seen == ["订单筛选"]
    assert any(e["type"] == "preview" for e in events)
    assert events[-1]["type"] == "done" and len(events[-1]["data"]["cases"]) == 2
    assert not client.post(f"/api/requirement-design/{pid}/REQ-000000000000", headers=auth_header, json={}).json()["ok"]

    tree = "/api/case-tree"
    assert client.get(tree, params=params, headers=auth_header).json()["data"]["nodes"] == []
    menu = client.post(tree, params=params, headers=auth_header,
                       json={"parentId": "", "name": "订单"}).json()["data"]["node"]["id"]
    feat = client.post(tree, params=params, headers=auth_header,
                       json={"parentId": menu, "name": "订单列表"}).json()["data"]["node"]["id"]
    assert not client.post(tree, params=params, headers=auth_header,
                           json={"parentId": "", "name": "订单"}).json()["ok"]

    case = dict(title="默认显示全部", priority="P1", precondition="已登录", steps="1. 打开订单列表",
                expected="显示全部订单", requirement=req["id"], nodeId=feat)
    saved = client.post("/api/case-center/manual", params=params, headers=auth_header, json=case).json()
    assert saved["ok"], saved
    items = client.get("/api/case-center/manual", params=params, headers=auth_header).json()["data"]["items"]
    assert len(items) == 1 and items[0]["nodeId"] == feat and items[0]["module"] == "订单列表"
    assert not client.delete(tree + "/" + feat, params=params, headers=auth_header).json()["ok"]
    other = client.post(tree, params=params, headers=auth_header,
                        json={"parentId": "", "name": "空目录"}).json()["data"]["node"]["id"]
    assert client.delete(tree + "/" + other, params=params, headers=auth_header).json()["ok"]
    assert not client.post("/api/case-center/manual", params=params, headers=auth_header,
                           json=dict(case, nodeId="not-exists", title="坏目录")).json()["ok"]
    assert not client.post("/api/case-center/manual", params=params, headers=auth_header,
                           json={"title": "无模块", "steps": "步骤", "expected": "结果"}).json()["ok"]
    plain = client.post("/api/case-center/manual", params=params, headers=auth_header,
                        json={"title": "普通用例", "module": "公共", "steps": "步骤", "expected": "结果"}).json()
    assert plain["ok"]


def test_design_parse_and_preview():
    result = design_ai.parse('{"summary":"范围","cases":[{"title":"用例一","steps":"1. 打开","expected":"展示"}]}')
    assert result["summary"] == "范围" and result["cases"][0]["priority"] == "P1"
    assert not design_ai.preview('[think]内部推理')
    partial = design_ai.preview('{"summary":"覆盖","cases":[{"title":"用例一","priority":"P0","steps":"1. 打开"')
    assert partial and partial["summary"] == "覆盖"
