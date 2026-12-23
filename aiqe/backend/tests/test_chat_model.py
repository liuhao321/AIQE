"""chat 模块测试：模型选择（对接模型中心）

用假的 ChatModel（不联网、不消耗模型额度）验证：
- 带 model_id → 用模型中心里那一条的配置
- 不带 model_id → 用「设为默认」的那条
- 模型中心一条模型都没有 → 回退 backend/.env 的 AI_MODEL_* 配置
- model_id 不存在 → 报「模型不存在」
- 切换模型 → 后端日志打的是新模型那条配置
"""
import pytest
from agentscope.credential import OpenAICredential
from agentscope.formatter import OpenAIChatFormatter
from agentscope.message import TextBlock
from agentscope.model import ChatModelBase, ChatResponse
from pydantic import BaseModel

from app.modules.chat import service


class FakeChatModel(ChatModelBase):
    """假的对话模型：记录被 build_model 传进来的配置"""

    class Parameters(BaseModel):
        pass

    def __init__(self, stream: bool = False):
        super().__init__(
            credential=OpenAICredential(api_key="fake-key"),
            model="fake-model",
            parameters=self.Parameters(),
            stream=stream,
        )
        self.formatter = OpenAIChatFormatter()

    async def _call_api(self, model_name, messages, tools=None, tool_choice=None, **kwargs):
        return ChatResponse(content=[TextBlock(text="ok")], is_last=True)


@pytest.fixture
def fake_build(monkeypatch):
    """替换 build_model，把每次传入的 config 记下来"""
    calls: list[dict | None] = []

    def _fake(stream: bool = False, config: dict | None = None):
        calls.append(config)
        return FakeChatModel(stream=stream)

    monkeypatch.setattr(service, "build_model", _fake)
    return calls


def _create_model(db, name, provider="openai", model_code="gpt-4", is_default=False):
    """直接写库造一条模型配置（绕开 HTTP，快）"""
    from app.modules.model_center import service as model_service

    row = model_service.create_model(
        db,
        {
            "name": name,
            "provider": provider,
            "model_code": model_code,
            "base_url": "https://api.example.com/v1",
            "api_key": "sk-test-key-123456",
        },
    )
    if is_default:
        model_service.set_default(db, row["id"])
        row = model_service.get_model(db, row["id"])
    return row


def test_with_model_id_uses_that_config(client, auth_header, fake_build):
    """带 model_id → 用那一条的配置"""
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        model = _create_model(db, "GPT-4", model_code="gpt-4")
    finally:
        db.close()

    r = client.post(
        "/api/chat",
        json={"message": "你好", "model_id": model["id"]},
        headers=auth_header,
    )
    assert r.json()["ok"] is True

    config = fake_build[-1]
    assert config is not None
    assert config["id"] == model["id"]
    assert config["provider"] == "openai"
    assert config["model_code"] == "gpt-4"
    assert config["base_url"] == "https://api.example.com/v1"
    assert config["api_key"] == "sk-test-key-123456"


def test_without_model_id_uses_default_model(client, auth_header, fake_build):
    """不带 model_id → 用「设为默认」的那条"""
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        _create_model(db, "普通模型", model_code="gpt-4")
        default = _create_model(db, "默认模型", model_code="gpt-4o", is_default=True)
    finally:
        db.close()

    r = client.post("/api/chat", json={"message": "你好"}, headers=auth_header)
    assert r.json()["ok"] is True

    config = fake_build[-1]
    assert config is not None
    assert config["id"] == default["id"]
    assert config["model_code"] == "gpt-4o"


def test_falls_back_to_env_when_model_center_empty(client, auth_header, fake_build):
    """模型中心一条模型都没有 → 回退 .env 配置（config=None）"""
    r = client.post("/api/chat", json={"message": "你好"}, headers=auth_header)
    assert r.json()["ok"] is True
    assert fake_build[-1] is None


def test_unknown_model_id_returns_404(client, auth_header, fake_build):
    """model_id 不存在 → 404「模型不存在」"""
    r = client.post(
        "/api/chat", json={"message": "你好", "model_id": "not-exist"}, headers=auth_header
    )
    assert r.status_code == 404
    assert r.json()["ok"] is False
    assert "模型不存在" in r.json()["message"]


def test_stream_uses_selected_model(client, auth_header, fake_build):
    """流式接口同样按 model_id 取配置"""
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        model = _create_model(db, "流式模型", model_code="gpt-4o-mini")
    finally:
        db.close()

    r = client.post(
        "/api/chat/stream",
        json={"message": "你好", "model_id": model["id"]},
        headers=auth_header,
    )
    assert r.status_code == 200
    assert fake_build[-1]["id"] == model["id"]


def test_log_records_selected_model(client, auth_header, fake_build, caplog):
    """日志里能看到用了哪条配置（且不打 Key）"""
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        model = _create_model(db, "日志模型", model_code="gpt-4-turbo")
    finally:
        db.close()

    with caplog.at_level("INFO", logger="app.chat"):
        client.post(
            "/api/chat",
            json={"message": "你好", "model_id": model["id"]},
            headers=auth_header,
        )

    text = caplog.text
    assert "使用模型" in text
    assert model["id"] in text
    assert "gpt-4-turbo" in text
    # Key 绝不能进日志
    assert "sk-test-key-123456" not in text


# ---------- 调用失败要快速暴露 ----------

def test_model_has_single_retry_layer():
    """SDK 自带的重试关掉，只留 AgentScope 一层（否则 4×3=12 次请求）"""
    from app.config import settings
    from app.modules.chat import model_factory

    model = model_factory.build_model(
        stream=False,
        config={
            "provider": "minimax",
            "api_key": "sk-test",
            "base_url": "http://127.0.0.1:9",
            "model_code": "MiniMax-M3",
        },
    )
    # AgentScope 这一层：可配，默认 1 次
    assert model.max_retries == settings.AI_MODEL_MAX_RETRIES
    assert model.retry_delay == settings.AI_MODEL_RETRY_DELAY
    # SDK 那一层：关掉
    assert model.client.max_retries == 0
    # 超时：网关挂住时不要无限等
    assert model.client.timeout == settings.AI_MODEL_TIMEOUT


def test_model_error_message_explains_no_channel():
    """网关上没通道的 503 → 翻译成能照着做的提示"""
    from app.modules.chat.service import _model_error_message

    exc = RuntimeError(
        "Error code: 503 - {'error': {'code': 'model_not_found', "
        "'message': 'No available channel for model MiniMax-M2.7 ...'}}"
    )
    msg = _model_error_message(exc, "MiniMax-M2.7")
    assert "没有可用通道" in msg
    assert "模型中心" in msg
    assert "MiniMax-M2.7" in msg
    # 原始那坨 JSON 不该再甩给用户
    assert "model_not_found" not in msg


def test_model_error_message_keeps_other_errors():
    """其它报错照原样带出去（只是加个前缀）"""
    from app.modules.chat.service import _model_error_message

    msg = _model_error_message(RuntimeError("连接超时"), "MiniMax-M3")
    assert msg.startswith("模型调用失败：")
    assert "连接超时" in msg
