import json
import pytest
from sqlalchemy import text

from app.config import settings
from app.db.session import SessionLocal
from app.modules.database_query import service
from app.modules.dashboard_stats.service import collect_manual_stats
from app.modules.automation_plan import service as plans
from app.modules.automation_flow import service as flows
from app.modules.testcase import service as cases


@pytest.fixture
def project(client, auth_header, tmp_path):
    data = client.post("/api/projects", headers=auth_header,
                       json={"name": "CaseDemo"}).json()["data"]
    params = {"projectId": data["id"]}
    assert client.get("/api/environments", headers=auth_header, params=params).json()["ok"]
    return {"headers": auth_header, "params": params}


@pytest.mark.parametrize("kind", ["manual", "web", "api", "app"])
def test_case_workflow(client, project, tmp_path, kind):
    url = "/api/case-center/" + kind
    row = dict(title="查找车辆", module="车辆", steps="查询", expected="有数据", target="{{TEST_URL}}/cars",
               params={"page": "1"})
    saved = client.post(url, json=row, **project).json()
    assert saved["ok"], saved
    cid = saved["data"]["id"]
    loaded = client.get(url, **project).json()["data"]["items"][0]
    assert loaded["id"] == cid and loaded["expected"] == "有数据"
    row.update(title="车辆列表", revision=loaded["revision"])
    assert client.put(url+"/"+cid, json=row, **project).json()["ok"]
    assert not client.put(url+"/"+cid, json=row, **project).json()["ok"]
    ws = str(tmp_path / "CaseDemo")
    if kind == "manual":
        assert collect_manual_stats(ws)["total"] == 1
        return
    assert cases.list_cases(ws, kind)[0]["case_title"] == "车辆列表"
    result = client.post(url+"/plan", json={"ids":[cid], "name":"Smoke", "environment":"default"}, **project).json()
    assert result["ok"], result
    plan = plans.get_plan(ws, result["data"]["planId"])
    assert plan["flows"][0]["nodeCount"] == 1
    assert plan["environmentKey"] == "default"
    assert result["data"]["flowId"] == plan["flows"][0]["sourceFlowId"]



def test_proposal_review(client, project, tmp_path):
    req = client.post("/api/requirements", json={"title":"派车"}, **project).json()["data"]
    base = "/api/case-center/manual"
    case = dict(title="派车成功", module="调度", steps="提交", expected="已派车")
    payload = dict(requirement=req["id"], version=req["version"], cases=[case, dict(case,title="空数据")])
    url = base + "/proposals"
    for n in (2, 0):
        assert client.post(url, json=payload, **project).json()["data"]["added"] == n
    data = client.get(base, **project).json()["data"]
    assert len(data["drafts"]) == 2 and not data["items"]
    def coverage():
        return client.get("/api/case-center/coverage/summary", **project).json()["data"]["counts"][req["id"]]
    assert coverage() == {"draft": 2}
    first, second = data["drafts"]
    action = dict(action="approve", case=dict(case, requirement=req["id"], result="passed"))
    target = url + "/" + first["id"]
    assert client.post(target, json=action, **project).json()["ok"]
    assert not client.post(target, json=action, **project).json()["ok"]
    saved = client.get(base, **project).json()["data"]["items"][0]
    assert saved["result"] == "pending" and saved["requirement"] == req["id"]
    change = dict(title="改版",version=req["version"])
    assert client.put("/api/requirements/"+req["id"],json=change, **project).json()["ok"]
    target = url + "/" + second["id"]
    assert not client.post(target, json=action, **project).json()["ok"]
    assert client.post(target, json={"action":"dismiss"}, **project).json()["ok"]
    assert not client.get(base, **project).json()["data"]["drafts"]
    assert coverage() == {"manual": 1}


def test_project_database_settings_and_dialect(client, project, tmp_path):
    from app.modules.env_var import service as variables
    env = "default"
    fixture = {"DB_HOST":"localhost", "DB_PORT":"3306", "DB_NAME":"demo", "DB_USER":"qa", "DB_PASSWORD":"fixture-only"}
    for key, value in fixture.items():
        variables.create_env_var(str(tmp_path / "CaseDemo"), env, key, "", value)
    url = "/api/database-query/"
    params = {**project["params"], "env":env, "driver":"mysql"}
    status = client.get(url+"config", params=params, headers=project["headers"]).json()
    assert status["data"] == {"missing":[]}
    assert "fixture-only" not in json.dumps(status)
    params["driver"] = "postgresql"
    assert "PG_USER" in str(client.get(url+"config", params=params, headers=project["headers"]).json()["data"])
    body = dict(table="Order", columns=["Case"], filters=[dict(field="Case", op="eq", value="O'Brien")])
    pg = client.post(url+"preview", params=params, headers=project["headers"], json=body).json()["data"]
    assert '"Order"' in pg["sql"] and "O''Brien" in pg["sql"]
    assert "O'Brien" in pg["parameters"].values()


def test_database_read_only(client, project, monkeypatch):
    assert settings.DB_NAME.startswith("aiqe_project_test_")
    root = "/api/database-query/"
    params = {**project["params"], "env":"default", "driver":"mysql"}
    headers = project["headers"]
    partial = client.get(root+"config", params=params, headers=headers).json()
    assert "DB_PASSWORD" in partial["data"]["missing"]
    with SessionLocal() as session:
        url = session.get_bind().url
        assert url.database == settings.DB_NAME
        session.execute(text("CREATE TABLE IF NOT EXISTS qa_demo (id INT PRIMARY KEY, label VARCHAR(100))"))
        session.execute(text("REPLACE INTO qa_demo VALUES (1,'Alpha'), (2,'Beta'), (3,'Beta 2')"))
        session.commit()
    opts = {k:getattr(url,k) for k in ("host","port","username","password","database")}
    monkeypatch.setattr(service, "_options", lambda *args: (opts, []))
    def call(path, **kw):
        fn = client.post if kw else client.get
        return fn(root+path, params=params, headers=headers, **kw).json()
    tables = call("catalog")
    assert tables["ok"], tables
    assert "qa_demo" in tables["data"]["tables"]
    spec = dict(table="qa_demo", columns=["id","label"], size=1, order="id", direction="DESC",
                filters=[dict(field="label",op="contains",value="Beta")])
    preview = call("preview",json=spec)
    assert preview["ok"], preview
    result = call("select",json=spec)
    assert result["ok"], result
    assert result["data"]["sql"] == preview["data"]["sql"]
    assert "Beta" not in preview["data"]["template"]
    assert "Beta" in preview["data"]["parameters"].values()
    assert result["data"]["rows"] == [[3,"Beta 2"]] and result["data"]["hasMore"]
    assert call("select",json=dict(spec,page=2))["data"]["rows"] == [[2,"Beta"]]
    assert not call("select",json=dict(spec,columns=["missing"]))["ok"]
    assert not call("select",json=dict(spec,size=1001))["ok"]
    assert not call("select",json=dict(spec,sql="SELECT 1"))["ok"]

