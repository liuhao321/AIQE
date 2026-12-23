import io

from openpyxl import load_workbook


def test_case_import_template_and_rows(client, auth_header):
    project = client.post("/api/projects", headers=auth_header, json={"name": "用例导入"}).json()["data"]
    pid = project["id"]
    params = {"projectId": pid}
    base = "/api/case-center/manual"
    res = client.get(base + "/template", params=params, headers=auth_header)
    assert res.status_code == 200
    book = load_workbook(io.BytesIO(res.content))
    assert [c.value for c in book.active[1]][:7] == ["用例标题", "前置条件", "测试步骤", "预期结果", "优先级", "所属用例目录", "关联需求"]
    req = client.post("/api/requirements", params=params, headers=auth_header, json={"title": "订单筛选"}).json()["data"]
    book.active.append(["按状态筛选", "已登录", "1. 打开订单列表\n2. 点击筛选", "显示列表\n只显示符合条件", "P0", "订单/订单列表", req["id"]])
    book.active.append(["无目录用例", "", "步骤一", "结果一", "", "", ""])
    book.active.append(["按标题关联", "", "输入关键字", "结果匹配", "", "", "订单筛选"])
    data = io.BytesIO()
    book.save(data)
    body = client.post(base + "/import", params=params, headers=auth_header,
                       files=[("sheet", ("用例.xlsx", data.getvalue()))]).json()
    assert body["ok"], body
    created = body["data"]
    assert len(created) == 3
    items = client.get(base, params=params, headers=auth_header).json()["data"]["items"]
    one = next(i for i in items if i["title"] == "按状态筛选")
    assert one["steps"] == "打开订单列表\n点击筛选"
    assert one["expected"] == "显示列表\n只显示符合条件"
    assert one["module"] == "订单列表" and one["requirement"] == req["id"] and one["priority"] == "P0"
    two = next(i for i in items if i["title"] == "无目录用例")
    assert two["module"] == "未分类" and not two["nodeId"]
    three = next(i for i in items if i["title"] == "按标题关联")
    assert three["requirement"] == req["id"]
    nodes = client.get("/api/case-tree", params=params, headers=auth_header).json()["data"]["nodes"]
    assert [(n["name"], bool(n["parentId"])) for n in nodes] == [("订单", False), ("订单列表", True)]

    bad_book = load_workbook(io.BytesIO(res.content))
    bad_book.active.append(["缺步骤", "", "", "结果", "P1", "", ""])
    bad = io.BytesIO()
    bad_book.save(bad)
    res2 = client.post(base + "/import", params=params, headers=auth_header,
                       files=[("sheet", ("坏.xlsx", bad.getvalue()))]).json()
    assert not res2["ok"] and "缺少测试步骤" in res2["message"]

    # 默认用例目录兜底（未填所属用例目录的行）
    nodes = client.get("/api/case-tree", params=params, headers=auth_header).json()["data"]["nodes"]
    menu = next(n["id"] for n in nodes if n["name"] == "订单")
    book3 = load_workbook(io.BytesIO(res.content))
    book3.active.append(["指定目录", "", "步骤", "结果", "P2", "订单", ""])
    book3.active.append(["用默认目录", "", "步骤", "结果", "P2", "", ""])
    d3 = io.BytesIO()
    book3.save(d3)
    res3 = client.post(base + "/import", params=params, headers=auth_header, data={"nodeId": menu},
                       files=[("sheet", ("用例3.xlsx", d3.getvalue()))]).json()
    assert res3["ok"], res3
    items = client.get(base, params=params, headers=auth_header).json()["data"]["items"]
    fallback = next(i for i in items if i["title"] == "用默认目录")
    assert fallback["nodeId"] == menu and fallback["module"] == "订单"
