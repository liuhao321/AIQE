"""按配置构建 AgentScope 的 ChatModel

- 模型 API（provider）、地址、Key、模型名全部来自 `app/config.py`（backend/.env）
- 换模型只改 .env，不动业务代码
- 同一套配置只构建一次（复用底层 HTTP 连接池）
"""
from agentscope.credential import (
    AnthropicCredential,
    DashScopeCredential,
    DeepSeekCredential,
    GeminiCredential,
    MiniMaxCredential,
    MoonshotCredential,
    OllamaCredential,
    OpenAICredential,
    VolcengineCredential,
    XAICredential,
)
from agentscope.model import (
    AnthropicChatModel,
    DashScopeChatModel,
    DeepSeekChatModel,
    GeminiChatModel,
    MiniMaxChatModel,
    MoonshotChatModel,
    OllamaChatModel,
    OpenAIChatModel,
    VolcengineChatModel,
    XAIChatModel,
)

from app.config import settings
from app.core.exceptions import BizException

# provider -> (凭证类, 对话模型类)
# openai 一项按「OpenAI 兼容接口」处理：把 AI_MODEL_BASE_URL 指向任意兼容网关即可
_PROVIDERS: dict[str, tuple[type, type]] = {
    "openai": (OpenAICredential, OpenAIChatModel),
    "dashscope": (DashScopeCredential, DashScopeChatModel),
    "anthropic": (AnthropicCredential, AnthropicChatModel),
    "deepseek": (DeepSeekCredential, DeepSeekChatModel),
    "moonshot": (MoonshotCredential, MoonshotChatModel),
    "minimax": (MiniMaxCredential, MiniMaxChatModel),
    "gemini": (GeminiCredential, GeminiChatModel),
    "volcengine": (VolcengineCredential, VolcengineChatModel),
    "xai": (XAICredential, XAIChatModel),
    "ollama": (OllamaCredential, OllamaChatModel),
}

# 已构建的模型实例缓存（key = 配置快照）
_model_cache: dict[tuple, object] = {}


def build_model():
    """构建（或复用）一个 ChatModel 实例

    Raises:
        BizException: provider 不支持 / 缺 Key / 缺模型名
    """
    provider = (settings.AI_MODEL_PROVIDER or "").strip().lower()
    if provider not in _PROVIDERS:
        raise BizException(
            f"不支持的模型 API：{provider or '(空)'}，可选：{'、'.join(_PROVIDERS)}",
            code=500,
        )

    api_key = (settings.AI_MODEL_API_KEY or "").strip()
    base_url = (settings.AI_MODEL_BASE_URL or "").strip()
    model_name = (settings.AI_MODEL_NAME or "").strip()

    cred_cls, model_cls = _PROVIDERS[provider]
    cred_fields = cred_cls.model_fields

    # 不是每家 API 都要 Key（ollama 本地就没有）
    if "api_key" in cred_fields and not api_key:
        raise BizException(
            "未配置模型 API Key（请在 backend/.env 设置 AI_MODEL_API_KEY）",
            code=500,
        )
    if not model_name:
        raise BizException(
            "未配置模型名称（请在 backend/.env 设置 AI_MODEL_NAME）",
            code=500,
        )

    cache_key = (
        provider,
        api_key,
        base_url,
        model_name,
        settings.AI_MODEL_CONTEXT_SIZE,
        settings.AI_MODEL_MAX_TOKENS,
        settings.AI_MODEL_TEMPERATURE,
    )
    if cache_key in _model_cache:
        return _model_cache[cache_key]

    credential = _build_credential(cred_cls, api_key, base_url)
    model = model_cls(
        credential=credential,
        model=model_name,
        parameters=_build_parameters(model_cls),
        stream=False,
        context_size=settings.AI_MODEL_CONTEXT_SIZE,
    )
    _model_cache[cache_key] = model
    return model


def _build_credential(cred_cls: type, api_key: str, base_url: str):
    """按凭证类支持的字段构造凭证（各家字段名不完全一样）"""
    fields = cred_cls.model_fields
    kwargs: dict = {}
    if "api_key" in fields:
        kwargs["api_key"] = api_key
    if base_url:
        if "base_url" in fields:
            kwargs["base_url"] = base_url
        elif "host" in fields:
            kwargs["host"] = base_url
    return cred_cls(**kwargs)


def _build_parameters(model_cls: type):
    """按目标 API 支持的字段构造 Parameters（不同 API 的参数集不一样）"""
    fields = model_cls.Parameters.model_fields
    kwargs: dict = {}
    if "max_tokens" in fields:
        kwargs["max_tokens"] = settings.AI_MODEL_MAX_TOKENS
    if "temperature" in fields:
        kwargs["temperature"] = settings.AI_MODEL_TEMPERATURE
    return model_cls.Parameters(**kwargs)
