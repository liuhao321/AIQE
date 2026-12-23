"""用模拟模型触发真实 AgentScope 工具，验证与手工接口读写一致。"""
import json

import pytest
from agentscope.message import ToolCallBlock

from app.modules.chat import project_tools, service
from app.modules.env_var import service as variables
from .test_chat import _parse_sse
from .test_chat_permission import ToolCallingChatModel, _make_project


def test_stream_to_business_page(client, auth_header, tmp_path, monkeypatch):
    ws = _make_project(tmp_path)
    variables.create_env_var(ws, "default", "DB_PASSWORD", "", "fixture-only")
    assert "fixture-only" not in service._environment_block(ws, "default")
    calls = [
        [ToolCallBlock(id="one", name="AIQESaveRequirement", input=json.dumps({"title":"Vehicle filter"}))],
        [ToolCallBlock(id="two", name="AIQERequirements", input="{}")],
        [ToolCallBlock(id="three", name="AIQERequirements", input='{"projectId":"other"}')],
        "ok",
    ]
    model = ToolCallingChatModel(scripts=calls, stream=True)
    monkeypatch.setattr(service, "build_model", lambda **kwargs: model)
    response = client.post("/api/chat/stream", json={"project_id":"pjtest","message":"保存测试需求"},
                           headers=auth_header)
    events = _parse_sse(response.text)
    assert events[-1]["type"] == "done", events[-1]
    assert [x["content"] for x in events if x["type"] == "delta"] == ["ok"]
    progress = [x for x in events if x["type"] == "tool" and x["phase"] == "end"]
    assert [x["state"] for x in progress] == ["success", "success", "error"], progress
    assert "destination" not in progress[-1]
    rows = client.get("/api/requirements", params={"projectId":"pjtest"}, headers=auth_header).json()["data"]["items"]
    assert len(rows) == 1 and rows[0]["title"] == "Vehicle filter"
    assert progress[0].get("destination") == {"view":"requirements","requirement":rows[0]["id"]}, progress


@pytest.mark.asyncio
async def test_manual_to_ai_and_back(client, auth_header, tmp_path):
    assert not project_tools.build_tools("", "pjtest")
    ws = _make_project(tmp_path)
    opts = dict(params={"projectId":"pjtest"},headers=auth_header)
    req = client.post("/api/requirements",json={"title":"Vehicles"},**opts).json()["data"]
    tools = {t.name:t for t in project_tools.build_tools(ws, "pjtest")}

    async def call(name, payload, state="success"):
        chunk = await tools[name].call(**payload)
        assert chunk.state.value == state, chunk
        return json.loads(chunk.content[0].text) if state == "success" else None

    assert (await call("AIQERequirements", {"requirement":req["id"]}))["version"] == req["version"]
    changed = dict(id=req["id"], version=req["version"],title="Search")
    version = (await call("AIQESaveRequirement",changed))["version"]
    await call("AIQESaveRequirement",changed,"error")
    row = dict(title="Lookup",module="Search",steps="query",expected="results",requirement=req["id"])
    batch = dict(requirement=req["id"],version=version,cases=[row])
    assert (await call("AIQEProposeCases",batch))["added"] == 1
    manual = client.get("/api/case-center/manual",**opts).json()["data"]
    assert not manual["items"] and manual["drafts"][0]["title"] == "Lookup"
    auto = dict(row,kind="web",target="{{TEST_URL}}")
    cid = (await call("AIQESaveAutomation",auto))["id"]
    case = (await call("AIQECases",{"kind":"web","caseId":cid}))
    assert case["title"] == "Lookup"
    await call("AIQESaveAutomation",dict(auto,caseId=cid,revision=case["revision"],title="Filter"))
    assert client.get("/api/case-center/web",**opts).json()["data"]["items"][0]["title"] == "Filter"
    plan = await call("AIQECreatePlan",dict(kind="web",environment="default",name="Demo",ids=[cid]))
    assert plan["planId"] and plan["flowId"]
    await call("AIQESaveAutomation",dict(auto,workspace="/tmp"),"error")
    sql = await call("AIQEPreviewSQL",dict(table="demo",columns=["name"],driver="mysql"))
    assert "SELECT" in sql["sql"]

