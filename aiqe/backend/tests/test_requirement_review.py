import io
import json
from pathlib import Path

from openpyxl import load_workbook
from app.modules.requirement import review_ai

PNG = (Path(__file__).resolve().parents[1] / "swagger_vendor/favicon-32x32.png").read_bytes()


def test_import_review_and_overwrite(client, auth_header, monkeypatch):
    project = client.post("/api/projects", json={"name": "评审"}, headers=auth_header).json()["data"]
    pid = project["id"]
    params = {"projectId": pid}
    base = "/api/requirement-reviews/" + pid
    reqs = "/api/requirements"
    menu = client.post("/api/requirement-tree", params=params, headers=auth_header,
                       json={"parentId": "", "name": "订单"}).json()["data"]["node"]["id"]

    # 需求列表导入：模板含验收标准列，上传原型图并按需求目录归类
    book = load_workbook(io.BytesIO(client.get(base + "/template", headers=auth_header).content))
    assert [c.value for c in book.active[1]][:5] == ["需求标题", "需求描述", "验收标准", "优先级", "需求文件名"]
    book.active.append(["订单筛选", "按状态筛选订单", "默认显示全部订单", "P0", "筛选.png"])
    book.active.append(["订单导出", "导出订单", "", "P1", ""])
    data = io.BytesIO()
    book.save(data)
    files = [("sheet", ("需求.xlsx", data.getvalue()))]
    assert not client.post(base + "/import", params=params, headers=auth_header, files=files).json()["ok"]
    files.append(("prototypes", ("筛选.png", PNG)))
    imported = client.post(base + "/import", params=params, headers=auth_header, files=files,
                           data={"nodeId": menu}).json()
    assert imported["ok"], imported
    created = imported["data"]
    assert len(created) == 2
    first = next(r for r in created if r["title"] == "订单筛选")
    assert first["acceptance"] == "默认显示全部订单" and first["priority"] == "P0"
    assert first["menu"] == "订单" and first["nodeId"] == menu
    assert [f["prototype"] for f in first["files"]] == [True]
    file_url = base + "/files/" + first["files"][0]["id"]
    assert client.get(file_url, headers=auth_header).content == PNG
    assert not client.get(base + "/files/" + first["files"][0]["id"]).json()["ok"]

    calls = []

    async def fake(config, draft, images, emit):
        calls.append((draft["title"], draft["acceptance"], [i["name"] for i in images]))
        emit({"type": "preview", "data": {"summary": "需要补充"}})
        return dict(verdict="需修改", summary="缺少匹配规则", issues=[], acceptance=[])

    monkeypatch.setattr(review_ai, "generate", fake)

    def stream(row, version=None):
        res = client.post(base + "/" + row["id"] + "/review?stream=true", headers=auth_header,
                          json={"version": version or row["version"]})
        assert res.headers["content-type"].startswith("text/event-stream")
        return [json.loads(line[6:]) for line in res.text.splitlines() if line.startswith("data: ")]

    events = stream(first)
    assert any(e["type"] == "preview" for e in events) and events[-1]["type"] == "done"
    reviewed = events[-1]["data"]
    assert reviewed["id"] == first["id"] and reviewed["review"]["result"]["summary"] == "缺少匹配规则"
    assert reviewed["review"]["version"] == reviewed["version"]
    assert calls == [("订单筛选", "默认显示全部订单", ["筛选.png"])]
    assert client.post(base + "/" + first["id"] + "/review?stream=true", headers=auth_header,
                       json={"version": first["version"]}).status_code == 409

    # 编辑需求：覆盖原需求，评审保留但版本落后 → 待复评
    body = {k: reviewed[k] for k in ("title", "description", "acceptance", "priority", "files", "status", "nodeId")}
    body.update(title="订单筛选（改）", version=reviewed["version"])
    edited = client.put(reqs + "/" + first["id"], params=params, headers=auth_header, json=body).json()["data"]
    assert edited["id"] == first["id"] and edited["title"] == "订单筛选（改）"
    assert edited["version"] != reviewed["version"] and edited["review"]["version"] == reviewed["version"]

    # 重新评审 → 已评审（仍在同一需求上覆盖）
    refreshed = stream(edited)[-1]["data"]
    assert refreshed["review"]["version"] == refreshed["version"]

    # 评审失败不覆盖已有评审
    async def broken(config, draft, images, emit):
        raise review_ai.model_error(RuntimeError("429 api_key=private"))

    monkeypatch.setattr(review_ai, "generate", broken)
    failed = stream(refreshed)
    assert failed[-1]["type"] == "error" and "额度" in failed[-1]["message"] and "private" not in str(failed)
    kept = client.get(reqs, params=params, headers=auth_header).json()["data"]["items"]
    target = next(r for r in kept if r["id"] == first["id"])
    assert target["review"]["result"]["summary"] == "缺少匹配规则"
    assert target["review"]["version"] == refreshed["version"]


def test_parse_ai_result():
    result = dict(verdict="通过", summary="通过", issues=[], acceptance=[])
    raw = chr(96) * 3 + "json\n" + json.dumps(result) + "\n" + chr(96) * 3
    assert review_ai.parse("<think>...</think>" + raw) == result


def test_prompt_includes_acceptance():
    data = json.loads(review_ai.prompt_text(
        {"title": "登录", "description": "输入账号", "acceptance": "登录成功进入首页", "priority": "P0"},
        [{"name": "登录页.png"}]))
    assert data["acceptance"] == "登录成功进入首页"
    assert data["title"] == "登录" and data["priority"] == "P0"
    assert data["原型图（按顺序）"] == ["登录页.png"]


def test_preview_only_contains_public_fields():
    assert not review_ai.preview('<think>{"summary":"不可见"}')
    raw = '<think>不可见</think>{"summary":"测试","thinking":"不可见","issues":[{"area":"权限","suggestion":"补充'
    assert review_ai.preview(raw) == dict(summary="测试", issues=[dict(area="权限", suggestion="补充")])
    assert not review_ai.preview('{"description":"说明","unknown":"隐藏"}')
    assert "超时" in review_ai.model_error(TimeoutError()).message
    assert "鉴权" in review_ai.model_error(RuntimeError("401 Invalid API key")).message
