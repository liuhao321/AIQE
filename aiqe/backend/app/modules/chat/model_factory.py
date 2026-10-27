"""按配置构建 AgentScope 的 ChatModel

配置有两个来源，按优先级：
1. **模型中心的模型配置**（`config` 参数，形状：
   `{"provider", "model_code", "base_url", "api_key"}`）—— 对话页选了哪个模型就用哪个
2. **backend/.env**（`AI_MODEL_PROVIDER` / `AI_MODEL_API_KEY` / `AI_MODEL_BASE_URL` /
   `AI_MODEL_NAME`）—— 没传 config 时的兜底

- 同一套配置只构建一次（复用底层 HTTP 连接池）
- 换模型只改配置，不动业务代码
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

# httpx2（anthropic / openai SDK 的底层 HTTP 客户端）的 brotli 解码器有 bug：
# 对 C 版 Brotli 包会调用 process(data, output_buffer_limit=...)，而 process() 不接受
# 这个关键字参数 → 一旦服务端用 br 压缩响应，流式读取就直接 TypeError。
# 规避方式：请求时不让服务端用 br 压缩（gzip / deflate 的解码器没有这个问题）。
_NO_BROTLI = {"default_headers": {"Accept-Encoding": "gzip, deflate"}}

# provider -> (凭证类, 对话模型类, 额外的 client 参数)
# openai 一项按「OpenAI 兼容接口」处理：把 AI_MODEL_BASE_URL 指向任意兼容网关即可
_PROVIDERS: dict[str, tuple[type, type, dict]] = {
    # —— 走 anthropic / openai SDK（底层 httpx2），需要规避 br ——
    "anthropic": (AnthropicCredential, AnthropicChatModel, _NO_BROTLI),
    "minimax": (MiniMaxCredential, MiniMaxChatModel, _NO_BROTLI),
    "openai": (OpenAICredential, OpenAIChatModel, _NO_BROTLI),
    "dashscope": (DashScopeCredential, DashScopeChatModel, _NO_BROTLI),
    "deepseek": (DeepSeekCredential, DeepSeekChatModel, _NO_BROTLI),
    "moonshot": (MoonshotCredential, MoonshotChatModel, _NO_BROTLI),
    "volcengine": (VolcengineCredential, VolcengineChatModel, _NO_BROTLI),
    # —— 各自独立的 SDK，不走 httpx2 ——
    "gemini": (GeminiCredential, GeminiChatModel, {}),
    "xai": (XAICredential, XAIChatModel, {}),
    "ollama": (OllamaCredential, OllamaChatModel, {}),
}

# 已构建的模型实例缓存（key = 配置快照）
_model_cache: dict[tuple, object] = {}


def _resolve_config(config: dict | None) -> tuple[str, str, str, str, str]:
    """把「模型中心的一条配置」或「.env 配置」归一成同一组字段

    Returns:
        (provider, api_key, base_url, model_name, 来源说明)
        来源说明用于报错文案：'模型中心' 或 '环境变量'
    """
    if config:
        provider = (config.get("provider") or "").strip().lower()
        api_key = (config.get("api_key") or "").strip()
        base_url = (config.get("base_url") or "").strip()
        model_name = (config.get("model_code") or "").strip()
        return provider, api_key, base_url, model_name, "模型中心"

    provider = (settings.AI_MODEL_PROVIDER or "").strip().lower()
    api_key = (settings.AI_MODEL_API_KEY or "").strip()
    base_url = (settings.AI_MODEL_BASE_URL or "").strip()
    model_name = (settings.AI_MODEL_NAME or "").strip()
    return provider, api_key, base_url, model_name, "环境变量"


def build_model(stream: bool = False, config: dict | None = None):
    """构建（或复用）一个 ChatModel 实例

    Args:
        stream: True = 模型侧开启流式（配合 AgentScope 的 reply_stream 逐字返回）；
            False = 一次性返回完整结果。
        config: 模型中心的模型配置（provider / model_code / base_url / api_key）；
            不传则用 backend/.env 里的 AI_MODEL_* 配置。

    Raises:
        BizException: provider 不支持 / 缺 Key / 缺模型名
    """
    provider, api_key, base_url, model_name, source = _resolve_config(config)

    if provider not in _PROVIDERS:
        raise BizException(
            f"不支持的模型 API：{provider or '(空)'}，可选：{'、'.join(_PROVIDERS)}",
            code=500,
        )

    cred_cls, model_cls, client_kwargs = _PROVIDERS[provider]
    cred_fields = cred_cls.model_fields

    # 不是每家 API 都要 Key（ollama 本地就没有）
    if "api_key" in cred_fields and not api_key:
        if source == "模型中心":
            raise BizException("所选模型没有配置 API Key", code=500)
        raise BizException(
            "未配置模型 API Key（请在 backend/.env 设置 AI_MODEL_API_KEY）",
            code=500,
        )
    if not model_name:
        if source == "模型中心":
            raise BizException("所选模型没有配置模型代码", code=500)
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
        stream,
    )
    if cache_key in _model_cache:
        return _model_cache[cache_key]

    credential = _build_credential(cred_cls, api_key, base_url)
    model = model_cls(
        credential=credential,
        model=model_name,
        parameters=_build_parameters(model_cls),
        stream=stream,
        context_size=settings.AI_MODEL_CONTEXT_SIZE,
        client_kwargs=client_kwargs,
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
