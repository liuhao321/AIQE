"""prompt_center 模块测试：提示词的增删改查

覆盖：
- 列表 / 详情 / 新增 / 编辑 / 删除
- 名称唯一（新增重复、改名撞车）
- 必填校验（名称 / 内容，空内容 / 纯空白）
- 内容摘要 contentSummary
- 列表排序（最近更新的排最前）
- 未登录访问
"""
import pytest

from app.modules.prompt_center.schemas import summarize

BASE = "/api/prompts"


def _payload(**over):
    data = {
        "name": "接口执行",
        "content": "你是一个接口测试助手，请根据接口文档生成测试用例。",
    }
    data.update(over)
    return data


# ---------- 列表 ----------

def test_list_empty(client, auth_header):
    r = client.get(BASE, headers=auth_header)
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["data"] == []


def test_list_requires_auth(client):
    r = client.get(BASE)
    assert r.status_code == 401
    assert r.json()["ok"] is False


# ---------- 新增 ----------

def test_create_prompt(client, auth_header):
    r = client.post(BASE, json=_payload(), headers=auth_header)
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    data = body["data"]
    assert data["id"]
    assert data["name"] == "接口执行"
    assert data["content"] == "你是一个接口测试助手，请根据接口文档生成测试用例。"
    assert data["contentSummary"] == "你是一个接口测试助手，请根据接口文档生成测试用例。"
    assert data["updatedAt"] > 0
    assert data["createdAt"] > 0


def test_create_prompt_appears_in_list(client, auth_header):
    client.post(BASE, json=_payload(), headers=auth_header)
    r = client.get(BASE, headers=auth_header)
    items = r.json()["data"]
    assert len(items) == 1
    assert items[0]["name"] == "接口执行"


def test_create_prompt_duplicate_name_conflicts(client, auth_header):
    client.post(BASE, json=_payload(), headers=auth_header)
    r = client.post(BASE, json=_payload(content="别的内容"), headers=auth_header)
    assert r.json()["ok"] is False
    assert "已存在" in r.json()["message"]


def test_create_prompt_missing_name_rejected(client, auth_header):
    payload = _payload()
    payload.pop("name")
    r = client.post(BASE, json=payload, headers=auth_header)
    assert r.json()["ok"] is False
    assert r.json()["message"] == "请输入提示词名称"


def test_create_prompt_missing_content_rejected(client, auth_header):
    payload = _payload()
    payload.pop("content")
    r = client.post(BASE, json=payload, headers=auth_header)
    assert r.json()["ok"] is False
    assert r.json()["message"] == "请输入提示词内容"


def test_create_prompt_blank_content_rejected(client, auth_header):
    r = client.post(BASE, json=_payload(content="   \n  "), headers=auth_header)
    assert r.json()["ok"] is False
    assert r.json()["message"] == "请输入提示词内容"


def test_create_prompt_blank_name_rejected(client, auth_header):
    r = client.post(BASE, json=_payload(name="  "), headers=auth_header)
    assert r.json()["ok"] is False
    assert r.json()["message"] == "请输入提示词名称"


def test_create_prompt_too_long_name_rejected(client, auth_header):
    r = client.post(BASE, json=_payload(name="名" * 101), headers=auth_header)
    assert r.json()["ok"] is False
    assert "不能超过" in r.json()["message"]


# ---------- 详情 ----------

def test_get_prompt(client, auth_header):
    created = client.post(BASE, json=_payload(), headers=auth_header).json()["data"]
    r = client.get(f"{BASE}/{created['id']}", headers=auth_header)
    assert r.json()["ok"] is True
    assert r.json()["data"]["name"] == "接口执行"


def test_get_missing_prompt_returns_404(client, auth_header):
    r = client.get(f"{BASE}/not-exist", headers=auth_header)
    assert r.status_code == 404
    assert r.json()["ok"] is False


# ---------- 编辑 ----------

def test_update_prompt(client, auth_header):
    created = client.post(BASE, json=_payload(), headers=auth_header).json()["data"]
    r = client.put(
        f"{BASE}/{created['id']}",
        json={"name": "接口执行（改）", "content": "新的提示词内容"},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    data = r.json()["data"]
    assert data["name"] == "接口执行（改）"
    assert data["content"] == "新的提示词内容"
    assert data["updatedAt"] >= created["updatedAt"]


def test_update_prompt_partial_keeps_other_field(client, auth_header):
    created = client.post(BASE, json=_payload(), headers=auth_header).json()["data"]
    r = client.put(
        f"{BASE}/{created['id']}",
        json={"name": "只改名字"},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    data = r.json()["data"]
    assert data["name"] == "只改名字"
    assert data["content"] == created["content"]


def test_update_prompt_same_name_allowed(client, auth_header):
    """改名成自己的原名不算冲突"""
    created = client.post(BASE, json=_payload(), headers=auth_header).json()["data"]
    r = client.put(
        f"{BASE}/{created['id']}",
        json={"name": "接口执行"},
        headers=auth_header,
    )
    assert r.json()["ok"] is True


def test_update_prompt_duplicate_name_conflicts(client, auth_header):
    client.post(BASE, json=_payload(name="A"), headers=auth_header)
    b = client.post(BASE, json=_payload(name="B"), headers=auth_header).json()["data"]
    r = client.put(f"{BASE}/{b['id']}", json={"name": "A"}, headers=auth_header)
    assert r.json()["ok"] is False
    assert "已存在" in r.json()["message"]


def test_update_missing_prompt_returns_404(client, auth_header):
    r = client.put(f"{BASE}/not-exist", json={"name": "x"}, headers=auth_header)
    assert r.status_code == 404
    assert r.json()["ok"] is False


def test_update_blank_content_rejected(client, auth_header):
    created = client.post(BASE, json=_payload(), headers=auth_header).json()["data"]
    r = client.put(f"{BASE}/{created['id']}", json={"content": "  "}, headers=auth_header)
    assert r.json()["ok"] is False


# ---------- 删除 ----------

def test_delete_prompt(client, auth_header):
    created = client.post(BASE, json=_payload(), headers=auth_header).json()["data"]
    r = client.delete(f"{BASE}/{created['id']}", headers=auth_header)
    assert r.json()["ok"] is True
    assert client.get(BASE, headers=auth_header).json()["data"] == []


def test_delete_missing_prompt_returns_404(client, auth_header):
    r = client.delete(f"{BASE}/not-exist", headers=auth_header)
    assert r.status_code == 404
    assert r.json()["ok"] is False


# ---------- 列表排序 ----------

def test_list_sorted_by_updated_at_desc(client, auth_header):
    a = client.post(BASE, json=_payload(name="A"), headers=auth_header).json()["data"]
    b = client.post(BASE, json=_payload(name="B"), headers=auth_header).json()["data"]

    # 改一下 A，让它变成最近更新的
    client.put(f"{BASE}/{a['id']}", json={"content": "改过的内容"}, headers=auth_header)

    items = client.get(BASE, headers=auth_header).json()["data"]
    assert [i["id"] for i in items][0] == a["id"]
    assert items[0]["content"] == "改过的内容"
    assert b["id"] in [i["id"] for i in items]


# ---------- 内容摘要 ----------

def test_summary_collapses_whitespace_and_truncates():
    assert summarize("a\n  b\t c") == "a b c"
    assert summarize("") == ""
    long_text = "字" * 100
    assert len(summarize(long_text)) == 61      # 60 字 + 省略号
    assert summarize(long_text).endswith("…")


def test_summary_used_in_list_response(client, auth_header):
    client.post(BASE, json=_payload(content="第一行\n第二行   第三行"), headers=auth_header)
    item = client.get(BASE, headers=auth_header).json()["data"][0]
    assert item["contentSummary"] == "第一行 第二行 第三行"
    # 正文完整保留（编辑弹窗要回填）
    assert item["content"] == "第一行\n第二行   第三行"


# ---------- 端到端：新增 → 列表 → 编辑 → 删除 ----------

def test_full_flow(client, auth_header):
    """用户验收路径：新增一条「接口执行」→ 列表能看到 → 编辑 → 删除"""
    created = client.post(BASE, json=_payload(), headers=auth_header).json()["data"]
    assert created["name"] == "接口执行"

    items = client.get(BASE, headers=auth_header).json()["data"]
    assert any(i["id"] == created["id"] and i["name"] == "接口执行" for i in items)

    updated = client.put(
        f"{BASE}/{created['id']}",
        json={"name": "接口执行 V2", "content": "V2 的内容"},
        headers=auth_header,
    ).json()["data"]
    assert updated["name"] == "接口执行 V2"
    assert updated["content"] == "V2 的内容"

    client.delete(f"{BASE}/{created['id']}", headers=auth_header)
    assert client.get(BASE, headers=auth_header).json()["data"] == []
