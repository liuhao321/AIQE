"""model_center 模块测试：模型配置的增删改查 + 设为默认 + Key 脱敏

覆盖：
- 列表 / 新增 / 详情 / 编辑 / 删除
- 设为默认（同 provider 唯一，跨 provider 互不影响）
- Key 明文永不出现在响应里；编辑时传空 = 保持原 Key
- 参数校验与业务错误
"""
import pytest

from app.modules.model_center import service


BASE = "/api/models"


def _payload(**over):
    data = {
        "name": "GPT-4",
        "provider": "openai",
        "model_code": "gpt-4",
        "base_url": "https://api.openai.com/v1",
        "api_key": "sk-secret-key-123456",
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

def test_create_model(client, auth_header):
    r = client.post(BASE, json=_payload(), headers=auth_header)
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    data = body["data"]
    assert data["id"]
    assert data["name"] == "GPT-4"
    assert data["provider"] == "openai"
    assert data["modelCode"] == "gpt-4"
    assert data["baseUrl"] == "https://api.openai.com/v1"
    assert data["isDefault"] is False
    assert data["updatedAt"] > 0


def test_create_model_appears_in_list(client, auth_header):
    client.post(BASE, json=_payload(), headers=auth_header)
    r = client.get(BASE, headers=auth_header)
    items = r.json()["data"]
    assert len(items) == 1
    assert items[0]["name"] == "GPT-4"


def test_create_model_duplicate_name_conflicts(client, auth_header):
    client.post(BASE, json=_payload(), headers=auth_header)
    r = client.post(BASE, json=_payload(model_code="gpt-4o"), headers=auth_header)
    assert r.json()["ok"] is False
    assert "已存在" in r.json()["message"]


def test_create_model_unknown_provider_rejected(client, auth_header):
    r = client.post(BASE, json=_payload(provider="not-a-provider"), headers=auth_header)
    assert r.json()["ok"] is False
    assert "接口类型" in r.json()["message"]


def test_create_model_missing_name_rejected(client, auth_header):
    payload = _payload()
    payload.pop("name")
    r = client.post(BASE, json=payload, headers=auth_header)
    assert r.json()["ok"] is False


# ---------- Key 脱敏 ----------

def test_api_key_never_returned_in_plaintext(client, auth_header):
    client.post(BASE, json=_payload(), headers=auth_header)
    list_body = client.get(BASE, headers=auth_header).json()
    detail_body = client.get(f"{BASE}/{list_body['data'][0]['id']}", headers=auth_header).json()

    # 列表和详情都不许出现明文 Key
    for body in (list_body, detail_body):
        assert "sk-secret-key-123456" not in str(body)

    # 列表里的每一条都只给脱敏值
    for item in list_body["data"]:
        assert "apiKey" not in item
        assert item["apiKeyMasked"] == "sk-***456"
        assert item["hasApiKey"] is True

    # 详情同理
    assert "apiKey" not in detail_body["data"]
    assert detail_body["data"]["apiKeyMasked"] == "sk-***456"
    assert detail_body["data"]["hasApiKey"] is True


def test_update_with_empty_key_keeps_original(client, auth_header):
    created = client.post(BASE, json=_payload(), headers=auth_header).json()["data"]
    r = client.put(
        f"{BASE}/{created['id']}",
        json={"name": "GPT-4 改名", "api_key": ""},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    assert r.json()["data"]["name"] == "GPT-4 改名"
    assert r.json()["data"]["apiKeyMasked"] == "sk-***456"


def test_update_with_new_key_replaces_masked_key(client, auth_header):
    created = client.post(BASE, json=_payload(), headers=auth_header).json()["data"]
    r = client.put(
        f"{BASE}/{created['id']}",
        json={"api_key": "sk-brand-new-key-999"},
        headers=auth_header,
    )
    assert r.json()["data"]["apiKeyMasked"] == "sk-***999"


def test_update_with_masked_value_treated_as_unchanged(client, auth_header):
    created = client.post(BASE, json=_payload(), headers=auth_header).json()["data"]
    masked = created["apiKeyMasked"]
    r = client.put(f"{BASE}/{created['id']}", json={"api_key": masked}, headers=auth_header)
    assert r.json()["data"]["apiKeyMasked"] == masked


# ---------- 编辑 ----------

def test_update_model(client, auth_header):
    created = client.post(BASE, json=_payload(), headers=auth_header).json()["data"]
    r = client.put(
        f"{BASE}/{created['id']}",
        json={"name": "GPT-4o", "model_code": "gpt-4o", "base_url": "https://gw.example.com/v1"},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    data = r.json()["data"]
    assert data["name"] == "GPT-4o"
    assert data["modelCode"] == "gpt-4o"
    assert data["baseUrl"] == "https://gw.example.com/v1"


def test_update_missing_model_returns_404(client, auth_header):
    r = client.put(f"{BASE}/not-exist", json={"name": "x"}, headers=auth_header)
    assert r.status_code == 404
    assert r.json()["ok"] is False


# ---------- 设为默认 ----------

def test_set_default(client, auth_header):
    a = client.post(BASE, json=_payload(name="A"), headers=auth_header).json()["data"]
    b = client.post(BASE, json=_payload(name="B"), headers=auth_header).json()["data"]

    r = client.post(f"{BASE}/{b['id']}/default", headers=auth_header)
    assert r.json()["ok"] is True
    assert r.json()["data"]["isDefault"] is True

    items = {i["id"]: i for i in client.get(BASE, headers=auth_header).json()["data"]}
    assert items[b["id"]]["isDefault"] is True
    assert items[a["id"]]["isDefault"] is False


def test_set_default_only_affects_same_provider(client, auth_header):
    oa = client.post(BASE, json=_payload(name="OA"), headers=auth_header).json()["data"]
    ob = client.post(BASE, json=_payload(name="OB"), headers=auth_header).json()["data"]
    deep = client.post(
        BASE,
        json=_payload(name="Deep", provider="deepseek", model_code="deepseek-chat"),
        headers=auth_header,
    ).json()["data"]

    client.post(f"{BASE}/{oa['id']}/default", headers=auth_header)
    client.post(f"{BASE}/{ob['id']}/default", headers=auth_header)
    client.post(f"{BASE}/{deep['id']}/default", headers=auth_header)

    items = {i["id"]: i for i in client.get(BASE, headers=auth_header).json()["data"]}
    assert items[ob["id"]]["isDefault"] is True
    assert items[oa["id"]]["isDefault"] is False
    # 跨 provider 不受影响
    assert items[deep["id"]]["isDefault"] is True


def test_set_default_missing_model_returns_404(client, auth_header):
    r = client.post(f"{BASE}/not-exist/default", headers=auth_header)
    assert r.status_code == 404
    assert r.json()["ok"] is False


# ---------- 删除 ----------

def test_delete_model(client, auth_header):
    created = client.post(BASE, json=_payload(), headers=auth_header).json()["data"]
    r = client.delete(f"{BASE}/{created['id']}", headers=auth_header)
    assert r.json()["ok"] is True
    assert client.get(BASE, headers=auth_header).json()["data"] == []


def test_delete_missing_model_returns_404(client, auth_header):
    r = client.delete(f"{BASE}/not-exist", headers=auth_header)
    assert r.status_code == 404
    assert r.json()["ok"] is False


# ---------- 接口类型下拉 ----------

def test_list_providers(client, auth_header):
    r = client.get(f"{BASE}/providers", headers=auth_header)
    assert r.json()["ok"] is True
    values = [p["value"] for p in r.json()["data"]]
    assert "openai" in values
    assert "anthropic" in values


# ---------- service 层（不经过 HTTP） ----------

def test_mask_api_key():
    assert service.mask_api_key("") == ""
    assert service.mask_api_key(None) == ""
    assert service.mask_api_key("abc") == "***"
    assert service.mask_api_key("sk-123456") == "sk-***456"


@pytest.mark.parametrize("provider", ["openai", "anthropic", "deepseek", "ollama"])
def test_service_accepts_known_providers(provider, client, auth_header):
    r = client.post(
        BASE,
        json=_payload(name=f"M-{provider}", provider=provider),
        headers=auth_header,
    )
    assert r.json()["ok"] is True
