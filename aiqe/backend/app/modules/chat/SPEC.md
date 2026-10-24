# chat 模块规范（AgentScope 对话接入 · 第一步）

> 目标：让 AIQE 测试平台具备最基础的对话能力。
> 本期范围：**只做后端**。不做前端页面、不做流式输出（SSE）、不做工作区绑定、不维护会话状态。

## 1. 接口契约

### POST /api/chat

需要登录（`Authorization: Bearer <token>`），与平台其他业务接口一致。

请求：

```json
{ "message": "用户说的话" }
```

| 字段 | 类型 | 约束 |
|------|------|------|
| message | string | 必填，长度 1 ~ 4000 |

响应（沿用平台统一格式 `{ok, message, data}`）：

```json
{
  "ok": true,
  "message": "回复成功",
  "data": { "reply": "Agent 回复的内容", "model": "实际使用的模型名" }
}
```

失败时 HTTP 仍为 200（或 401 / 422），body 为 `{"ok": false, "message": "错误信息", "data": null}`。

## 2. 实现要点

| 决策 | 原因 |
|------|------|
| 每次请求新建 `Agent` 实例 | AgentScope 的 `Agent.state` 持有上下文（工作记忆），随实例走。新建实例 = 每次都是独立一问一答，不带上一轮历史 |
| `ChatModel` 按配置缓存复用 | 模型对象本身无会话状态（`__call__` 显式接收 messages），复用可让 HTTP 连接池生效 |
| 模型 `stream=False` | 本期不做流式输出，底层也走一次性返回 |
| 业务失败抛 `BizException` | 由 `error_handler` 统一转 `{ok:false, message}`，不在 router 里 `return fail()` |
| 错误分两类处理 | AgentScope 上游报错可能**抛异常**，也可能把错误写进 `Msg.finished_reason` / `Msg.error`，两种都要兜住 |

## 3. 配置项（全部来自 `backend/.env`）

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `AI_MODEL_PROVIDER` | `openai` | 模型 API：`openai`(兼容) / `dashscope` / `anthropic` / `deepseek` / `moonshot` / `minimax` / `gemini` / `volcengine` / `xai` / `ollama` |
| `AI_MODEL_API_KEY` | 空 | 模型 API Key。`ollama` 不需要 |
| `AI_MODEL_BASE_URL` | 空 | 接口地址，留空用官方地址。OpenAI 兼容一般要带 `/v1`，例如 `https://api.deepseek.com/v1` |
| `AI_MODEL_NAME` | `gpt-4o-mini` | 模型名 |

**当前实际配置**（本机 `backend/.env`）：MiniMax 走 Anthropic 兼容接口 ——
`AI_MODEL_PROVIDER=minimax`、`AI_MODEL_BASE_URL=https://api.minimaxi.com/anthropic`、
`AI_MODEL_NAME=MiniMax-M3`。AgentScope 2.0.10 内置 `MiniMaxChatModel`（内部走
`anthropic.AsyncAnthropic`），正好对上这个接口，不用自己拼 SDK。
| `AI_MODEL_CONTEXT_SIZE` | `128000` | 上下文窗口（用于 AgentScope 压缩阈值计算） |
| `AI_MODEL_MAX_TOKENS` | `2048` | 单次回复最大 token（目标 API 不支持该参数时自动忽略） |
| `AI_MODEL_TEMPERATURE` | `0.7` | 采样温度（目标 API 不支持该参数时自动忽略） |
| `AI_AGENT_NAME` | `AIQE-Assistant` | 智能体名（出现在消息 / 日志里） |
| `AI_AGENT_SYSTEM_PROMPT` | 见 `.env.example` | 智能体系统提示词 |

换模型只改 `.env`，不动业务代码。

## 4. 文件结构

```
app/modules/chat/
├── SPEC.md          # 本文件
├── router.py        # POST /api/chat
├── schemas.py       # ChatReq
├── model_factory.py # 按配置构建 ChatModel（provider 注册表 + 实例缓存）
└── service.py       # 组装 Agent、跑一轮、取回复文本
```

## 5. 测试

`tests/test_chat.py`，用假的 `ChatModel`（不联网）覆盖：

- 正常对话 → `ok:true`，`data.reply` 有内容
- 未登录 → 401
- 入参非法（空字符串 / 超长）→ 422
- 上游报错 → `ok:false`
- 未配置 API Key → `ok:false`
- **连续两轮互不串上下文** → 第二次请求的模型输入里没有第一轮的用户消息

## 6. 本期不做

- ❌ 前端聊天页面
- ❌ SSE / 流式输出
- ❌ 工作区（项目目录）绑定与文件读写工具
- ❌ 会话持久化 / 多轮上下文
- ❌ 工具调用（Toolkit 留空）
