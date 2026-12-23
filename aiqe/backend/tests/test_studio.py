import pytest
from sqlalchemy import text
from app.db.session import SessionLocal
from app.modules.studio.engine import execute


@pytest.fixture
def api(client, auth_header, tmp_path):
    p = client.post(
        "/api/projects", headers=auth_header, json={"name": "Studio"}
    ).json()["data"]["id"]

    def request(method, url, data=None, fail=False):
        path = "/api/studio/" + p + url if not url.startswith("/api/") else url + "?projectId=" + p
        res = client.request(method, path, headers=auth_header, json=data)
        payload = res.json()
        if fail:
            assert not payload.get("ok"), res.text
            return
        assert payload.get("ok"), res.text[:500]
        return payload["data"]

    request.pid = p
    return request


def fixture(api):
    dataset = api("PUT", "/assets/dataset", dict(name="cars", rows=[{"count": 1}, {"count": 2}]))
    frag = api(
        "PUT",
        "/assets/fragment",
        dict(
            name="sample",
            steps=[
                dict(action="mock", value={"items": ["car"]}),
                dict(action="extract", target="items.0", saveAs="car"),
            ],
        ),
    )
    return api(
        "PUT",
        "/assets/scenario",
        dict(
            name="vehicle",
            dataset=dataset["id"],
            steps=[
                dict(action="include", target=frag["id"]),
                dict(action="assert", target="items", op="contains", value="{{car}}"),
                dict(action="assert", target="items", op="count", value="{{count}}"),
            ],
        ),
    )


def test_web_snap_to_report(api, monkeypatch):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    from pathlib import Path
    import json
    from app.modules.studio import web
    from app.modules.project.service import get_project

    class Page(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type","text/html")
            self.end_headers()
            self.wfile.write(b'<button onclick="this.innerText=\'Done\'">Confirm</button>')

    with SessionLocal() as db:
        ws=Path(get_project(db,api.pid)["workspace_path"])
    key="Orders/Create/json/dom_001.json"
    doc=ws/"AI-信息采集"/key
    doc.parent.mkdir(parents=True)
    doc.write_text(json.dumps(dict(content='- button "Confirm"',url="https://example.com/")))
    img=doc.parents[1]/"img"
    img.mkdir()
    (img/"screenshot_001.png").write_bytes(b"fixture")
    s=ThreadingHTTPServer(("127.0.0.1",0),Page)
    Thread(target=s.serve_forever,daemon=True).start()
    try:
        api("PUT","/assets/site",dict(name="fixture",environment="default",base=f"http://127.0.0.1:{s.server_port}"))
        page=api("GET","/web/page?key="+key)
        doc.write_text(json.dumps(dict(content='- button "Confirm"',url="https://example.com/?id=1#/orders?x=1")))
        assert api("GET","/web/page?key="+key)["path"]=="/#/orders"
        doc.write_text(json.dumps(dict(content='- button "Confirm"',url="https://example.com/")))
        element=api("PUT","/assets/element",dict(name="Confirm",pages=[key],selector=page["elements"][0]["selector"]))
        fragment=api("PUT","/assets/fragment",dict(name="Open",steps=[dict(action="open",target="/")]))
        case=api("POST","/api/case-center/manual",dict(module="Orders",title="Confirm",steps="Click",expected="Done"))
        link=api("PUT","/web/links",dict(id=case["id"],pages=[key]))
        assert api("GET","/web/links")==[link]
        api("PUT","/web/links",dict(link,pages=[]))
        api("PUT","/web/links",link,fail=True)
        async def generate(config,context,*,instructions,decoder):
            assert context["cases"][0]["expected"]=="Done" and "E0" in instructions
            return decoder(json.dumps(dict(name="Confirm",steps=[dict(action="include",target="F0"),
                dict(action="click",target="E0"),dict(action="visible",target="E1")])))
        monkeypatch.setattr(web.design_ai,"generate",generate)
        done=api("PUT","/assets/element",dict(name="Done",selector="text=Done"))
        draft=api("POST","/web/design/automation",dict(pages=[key],cases=[case["id"]],
            elements=[element["id"],done["id"]],fragments=[fragment["id"]]))
        sc=api("PUT","/assets/scenario",dict(**draft,source="web:scenario",cases=[case["id"]],pages=[key]))
        plan=api("PUT","/assets/schedule",dict(name="Regression",environment="default",scenario=sc["id"],enabled=False))
        for n in [1,0]:
            run=api("POST","/runs",dict(environment=plan["environment"],scenario=plan["scenario"],debugUntil=n))
            result=api("GET","/runs/"+run["id"])
            assert result["web"] and result["state"]=="passed",result
            assert len(result["result"][0]["steps"])==(n or 3)
        api("DELETE","/assets/element/"+element["id"]+"?revision="+str(element["revision"]),fail=True)
        api("GET","/web/page?key=../bad/json/dom_001.json",fail=True)
    finally:
        s.shutdown()
        s.server_close()


def test_snapshot(api):
    sc = fixture(api)
    req = dict(scenario=sc["id"], environment="default", requestKey="ci-1")
    saved = api("POST", "/runs", req)
    assert api("POST", "/runs", req)["id"] == saved["id"]
    detail = api("GET", "/runs/" + saved["id"])
    assert detail["state"] == "failed" and detail["passed"] == detail["failed"] == 1, detail
    assert len(detail["result"][1]["steps"]) == 4
    sc["steps"].pop()
    new = api("PUT", "/assets/scenario", sc)
    api("PUT", "/assets/scenario", sc, True)
    api("DELETE", "/assets/dataset/" + sc["dataset"] + "?revision=1", fail=True)
    assert api("POST", "/assets/scenario/" + sc["id"] + "/export").endswith(".json")
    assert (
        api("POST", "/runs", dict(environment="default", parent=detail["id"]))["snapshot"]
        == detail["snapshot"]
    )
    api("POST", "/runs", dict(scenario=new["id"], environment="default"))
    assert api("GET", "/runs")[0]["state"] == "passed"
    assert api("GET", "/events")


def test_remote(api):
    sc = fixture(api)
    node = api("PUT", "/assets/node", dict(name="win"))
    path = "/workers/" + node["id"]
    launch = dict(scenario=sc["id"], environment="default", runner=node["id"])
    api("POST", "/runs", launch)
    job = api("POST", path + "/pull")
    assert not api("POST", path + "/pull")
    ticket = dict(id=job["id"], lease=job["lease"])
    assert api("POST", path + "/heartbeat", ticket)
    answer = dict(**ticket, result=execute(job["plan"], job["variables"]))
    api("POST", path + "/finish", {**answer, "lease": "expired"}, True)
    api("POST", path + "/finish", answer)
    api("POST", path + "/finish", answer, True)
    assert api("GET", "/runs")[0]["passed"] == 1
    api("PUT", "/assets/schedule", dict(name="daily", **launch))
    assert api("POST", "/tick") == []
    with SessionLocal() as db:
        db.execute(
            text(
                "UPDATE project_documents SET payload=JSON_SET(payload,'$.nextRun',0) WHERE kind='schedule' AND project_id=:p"
            ),
            dict(p=api.pid),
        )
        db.commit()
    assert len(api("POST", "/tick")) == 1
    assert api("POST", "/tick") == []


def test_manual(api):
    req = api("POST", "/api/requirements", {"title": "New"})
    assert api("GET", "/overview")["requirements"]
    point = api("PUT", "/assets/point", dict(name="AC", requirement=req["id"], version=req["version"]))
    api("PUT", "/assets/point", {**point, "version": "old"}, True)
    from app.modules.case_center.service import save
    from app.modules.case_center.schemas import CaseIn
    from app.modules.project.service import get_project

    with SessionLocal() as db:
        ws = get_project(db, api.pid)["workspace_path"]
        case = save(
            ws,
            "manual",
            CaseIn(title="Check", module="Car", requirement=req["id"], steps="search", expected="OK"),
        )
    asset = api("PUT", "/assets/point", {**point, "cases": [case["id"]]})
    run = api("POST", "/runs", dict(environment="default", cases=asset["cases"], point=asset["id"]))
    assert run["pointRevision"] == asset["revision"]
    assert api("GET", "/assets/point?compact=true")[0]["name"] == "AC"
    mark = dict(revision=run["updated"], caseId=case["id"], state="blocked", notes="waiting")
    result = api("POST", "/runs/" + run["id"] + "/mark", mark)
    assert result["state"] == "failed"
    api("POST", "/runs/" + run["id"] + "/mark", mark, True)
    assert api("GET", "/summary")["failed"] == 1


@pytest.mark.asyncio
async def test_ai_studio(api, admin_user):
    from app.modules.chat.project_tools import build_tools
    from app.modules.project.service import get_project

    with SessionLocal() as db:
        ws = get_project(db, api.pid)["workspace_path"]
    tools = {t.name: t for t in build_tools(ws, api.pid, admin_user["id"])}
    result = await tools["AIQECreateScenario"].call(
        name="AI sample",
        steps=[{"action": "mock", "value": {"n": 0}}, {"action": "assert", "target": "n", "value": 0}],
    )
    assert result.state.value == "success", result
    scenario = api("GET", "/assets/scenario")[0]
    api("POST", "/runs", dict(scenario=scenario["id"], environment="default"))
    result = await tools["AIQERuns"].call()
    assert "passed" in result.content[0].text
    assert (await tools["AIQEStudio"].call(kind="scenario", id=scenario["id"])).state.value == "success"


def test_api_flow(api):
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200 if self.path in ["/cars", "/cars/7"] else 404)
            self.end_headers()
            self.wfile.write(b'{"id":7,"brand":"Demo"}')

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            api(
                "PUT",
                "/assets/site",
                dict(name="stage", environment="default", base=f"http://127.0.0.1:{server.server_port}"),
            )
            scenario = api(
                "PUT",
                "/assets/scenario",
                dict(
                    name="flow",
                    steps=[
                        dict(action="http", target="/cars"),
                        dict(action="extract", target="id", saveAs="id"),
                        dict(action="http", target="/cars/{{id}}"),
                        dict(action="assert", target="brand", value="Demo"),
                    ],
                ),
            )
            result = api("POST", "/runs", dict(scenario=scenario["id"], environment="default"))
            item = api("GET", "/runs/" + result["id"])
            assert item["state"] == "passed", item
            assert "Demo" not in str(item["result"])
        finally:
            server.shutdown()
            thread.join()


def test_sql_assertion(api, monkeypatch):
    from contextlib import contextmanager
    from sqlalchemy import create_engine
    from app.modules.database_query import service as database

    @contextmanager
    def connection(*args):
        with create_engine("sqlite://").connect() as conn:
            conn.exec_driver_sql("CREATE TABLE cars (id INT, email TEXT)")
            conn.exec_driver_sql("INSERT INTO cars VALUES (1,'example')")
            yield conn

    monkeypatch.setattr(database, "connection", connection)
    query = dict(table="cars", columns=["id", "email"])
    with connection() as conn:
        assert database.query(conn, database.QuerySpec(**query), "mysql")["rows"] == [[1, "••••••"]]
    fav = api("PUT", "/assets/favorite", dict(name="demo", spec=query))
    sc = api(
        "PUT",
        "/assets/scenario",
        dict(
            name="query",
            steps=[dict(action="query", target=fav["id"]), dict(action="assert", target="0.id", value=1)],
        ),
    )
    row = api("POST", "/runs", dict(environment="default", scenario=sc["id"]))
    assert api("GET", "/runs/" + row["id"])["state"] == "passed"
