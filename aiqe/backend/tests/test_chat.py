"""chat 模块测试：POST /api/chat

用假的 ChatModel（不联网、不消耗模型额度）覆盖各种路径。
"""
import pytest
from agentscope.credential import OpenAICredential
from agentscope.formatter import OpenAIChatFormatter
from agentscope.message import TextBlock
from agentscope.model import ChatModelBase, ChatResponse
from pydantic import BaseModel

from app.config import settings
from app.modules.chat import service


class FakeChatModel(ChatModelBase):
    """假的对话模型：按预设返回文本，并记录每次收到的消息"""

    class Parameters(BaseModel):
        pass

    def __init__(self, reply: str = "你好，我是 AIQE 助手", error: Exception | None = None):
        super().__init__(
            credential=OpenAICredential(api_key="fake-key"),
            model="fake-model",
            parameters=self.Parameters(),
            stream=False,
        )
        # 真实模型类会自带 formatter，Agent 需要用它做输入格式转换
        self.formatter = OpenAIChatFormatter()
        self.reply = reply
        self.error = error
        self.calls: list = []

    async def _call_api(self, model_name, messages, tools=None, tool_choice=None, **kwargs):
        self.calls.append(messages)
        if self.error is not None:
            raise self.error
        return ChatResponse(content=[TextBlock(text=self.reply)], is_last=True)


@pytest.fixture
def fake_model(monkeypatch):
    """把 service 里用到的 build_model 换成假的模型"""
    model = FakeChatModel()
    monkeypatch.setattr(service, "build_model", lambda: model)
    return model


def test_chat_success(client, auth_header, fake_model):
    """正常对话 → ok:true，data.reply 是 Agent 的回复"""
    r = client.post("/api/chat", json={"message": "你好"}, headers=auth_header)
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["message"] == "回复成功"
    assert body["data"]["reply"] == "你好，我是 AIQE 助手"
    assert body["data"]["model"] == "fake-model"


def test_chat_requires_login(client, fake_model):
    """未登录 → 401"""
    r = client.post("/api/chat", json={"message": "你好"})
    assert r.status_code == 401
    assert r.json()["ok"] is False


def test_chat_invalid_token(client, fake_model):
    """无效 token → 401"""
    r = client.post("/api/chat", json={"message": "你好"},
                    headers={"Authorization": "Bearer invalid.token.here"})
    assert r.status_code == 401
    assert r.json()["ok"] is False


def test_chat_empty_message(client, auth_header, fake_model):
    """空字符串 → 422"""
    r = client.post("/api/chat", json={"message": ""}, headers=auth_header)
    assert r.status_code == 422
    assert r.json()["ok"] is False


def test_chat_missing_field(client, auth_header, fake_model):
    """缺少 message 字段 → 422"""
    r = client.post("/api/chat", json={}, headers=auth_header)
    assert r.status_code == 422
    assert r.json()["ok"] is False


def test_chat_message_too_long(client, auth_header, fake_model):
    """超长消息 → 422"""
    r = client.post("/api/chat", json={"message": "啊" * 5000}, headers=auth_header)
    assert r.status_code == 422
    assert r.json()["ok"] is False


def test_chat_model_error(client, auth_header, monkeypatch):
    """上游模型报错 → 业务失败（ok:false），不抛 500"""
    model = FakeChatModel(error=RuntimeError("连接模型服务失败"))
    monkeypatch.setattr(service, "build_model", lambda: model)

    r = client.post("/api/chat", json={"message": "你好"}, headers=auth_header)
    body = r.json()
    assert body["ok"] is False
    assert "模型调用失败" in body["message"]
    assert "连接模型服务失败" in body["message"]


def test_chat_missing_api_key(client, auth_header, monkeypatch):
    """没配 API Key → 业务失败，并提示怎么配"""
    monkeypatch.setattr(settings, "AI_MODEL_API_KEY", "")

    r = client.post("/api/chat", json={"message": "你好"}, headers=auth_header)
    body = r.json()
    assert body["ok"] is False
    assert "AI_MODEL_API_KEY" in body["message"]


def test_chat_unsupported_provider(client, auth_header, monkeypatch):
    """provider 配错 → 业务失败，并列出可选值"""
    monkeypatch.setattr(settings, "AI_MODEL_PROVIDER", "not-a-provider")

    r = client.post("/api/chat", json={"message": "你好"}, headers=auth_header)
    body = r.json()
    assert body["ok"] is False
    assert "不支持的模型 API" in body["message"]
    assert "openai" in body["message"]


def test_chat_no_context_leak(client, auth_header, fake_model):
    """连续两轮互不串上下文（每次都是独立一问一答）"""
    client.post("/api/chat", json={"message": "第一条问题"}, headers=auth_header)
    client.post("/api/chat", json={"message": "第二条问题"}, headers=auth_header)

    assert len(fake_model.calls) == 2

    second_round_texts = [
        block.text
        for msg in fake_model.calls[1]
        for block in msg.content
        if isinstance(block, TextBlock)
    ]
    assert not any("第一条问题" in t for t in second_round_texts)
    assert any("第二条问题" in t for t in second_round_texts)
