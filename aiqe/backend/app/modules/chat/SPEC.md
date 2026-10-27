# chat 模块规范（AgentScope 对话接入）

> 目标：让 AIQE 测试平台具备基础对话能力。
> 能力：一问一答 + 流式返回 + **会话状态（真多轮）** + **项目工作空间绑定** + **模型选择**。
> 不做：前端页面（见 `aiqe/web/src/modules/chat/SPEC.md`）、工作区外的文件访问。

## 1. 接口契约

三个接口都需要登录（`Authorization: Bearer <token>`）。

### POST /api/chat —— 一次性问答

请求：

```json
{
  "message": "用户说的话",
  "session_id": "可选：不传则新建会话，响应里返回新的 session_id",
  "project_id": "可选：带上则 Agent 可以读写该项目的工作空间",
  "model_id": "可选：模型中心的模型配置 id（见 §4）"
}
```

响应（沿用平台统一格式 `{ok, message, data}`）：

```json
{
  "ok": true,
  "message": "回复成功",
  "data": { "reply": "...", "model": "MiniMax-M3", "session_id": "be38a30d..." }
}
```

### POST /api/chat/stream —— 流式问答（SSE）

请求体同上。响应 `Content-Type: text/event-stream`，每帧一行 `data: <json>`，以空行分隔：

```json
{"type": "start", "model": "MiniMax-M3", "session_id": "be38a30d..."}
{"type": "delta", "content": "增量文本"}
{"type": "done"}
{"type": "error", "message": "错误信息"}
```

**鉴权失败不会走 SSE**：鉴权在开流之前完成，401 / 422 返回的是普通 JSON。

> 为什么用 POST 而不是 GET：`EventSource` 不能自定义请求头，带不了 `Authorization`；
> 前端用 `fetch` + `ReadableStream` 手动解析 SSE，token 放请求头更安全
> （放 URL 里会被网关 / 访问日志记下来）。

### DELETE /api/chat/sessions/{session_id}

删除该用户的会话（前端「新建会话」时调用，清理服务端存的上下文）。

## 2. 会话状态（真多轮）

AgentScope 的 `AgentState` 里 `context` 存着完整对话历史。做法：

1. 按 `session_id` 从 `chat_sessions` 表读出 `AgentState`（JSON）
2. 读不到就新建 `AgentState(session_id=...)`
3. 用它构造 Agent：`Agent(..., state=state)`
4. 跑完一轮后把 `state.model_dump_json()` 写回库

**表**：

```sql
chat_sessions (id, user_id, project_id, title, state_json, message_count, created_at, updated_at)
PRIMARY KEY (id, user_id)
```

- 会话按 `(session_id, user_id)` 隔离：别的用户拿同一个 session_id 也读不到
- `title` 取第一条用户消息（前 50 字），给以后做「会话列表」用
- **并发**：同一 session_id 的请求用进程内的 `asyncio.Lock` 排队，
  否则后写的状态会把先写的覆盖掉（多进程部署仍需 DB 层加锁）

## 3. 工作空间绑定

带上 `project_id` 时：

1. 查项目拿到 `workspace_path`（目录不存在就不给工具）
2. 用 `build_toolkit(workspace_path)` 构造工具集挂给 Agent
3. 系统提示词追加一段工作空间说明（目录、可用工具、越界会被拒）

### 工具与权限边界

| 工具 | 说明 |
|------|------|
| Read / Write / Edit / Glob | 文件读写，路径**必须**在项目工作空间目录内 |
| Grep | 按内容搜索，依赖本机的 `rg`（ripgrep）；没装就不给这个工具 |
| Bash | 跑脚本，**默认不给**（见下） |

**路径限制由后端强制**（`ProjectBackend`）：所有文件操作先过一遍
`resolve_path()`，越出项目目录直接抛 `WorkspaceAccessError`。
Bash 的命令行也会扫一遍：出现 `..` 或越界的绝对路径就拒绝。

**Bash 默认关闭**（`.env` 的 `AI_ENABLE_BASH_TOOL`，默认 `false`）：
Bash 不是操作系统级沙箱 —— 它跑的是服务器上的真实进程、继承运行账号的全部权限，
路径拦截只是启发式（命令可以变形绕过），挡不住有心的构造。所以默认不给，
要了再显式打开。

**glob 模式不是路径**：`**/*`、`sub/*` 这类模式里的 `/*` 不是绝对路径，
守卫按「通配符之前的字面前缀」判断，所以 `**/*` 能用、`/etc/*` 会被拦。

## 4. 模型选择（对接「模型中心」）

模型中心（`app/modules/model_center/`）存着可用的模型配置。
对话页选中了哪条配置，就把它当成本次调用的模型。

**取值顺序**（`model_factory.build_model(stream, config)` 的 `config` 参数）：

| 情况 | 用的配置 |
|------|----------|
| 请求带了 `model_id` | 模型中心里那一条（`provider` / `model_code` / `base_url` / `api_key`） |
| 没带 `model_id`，模型中心有默认模型 | 默认模型（`is_default=1` 里最近更新的那条） |
| 模型中心一条模型都没有 | 回退到 `backend/.env` 的 `AI_MODEL_*`（见 §6） |

**解析入口**：`model_center.service.resolve_for_chat(db, model_id)`
→ 传了 id 取那一条（**不存在抛 `NotFound`「模型不存在」**），没传取默认模型，
都没有返回 `None`（调用方据此回退 `.env`）。

**日志**：每次发消息都会打一行（**不打 Key**），用于确认到底用了哪条配置：

```
[chat] 使用模型: id=m261024203055123 name=GPT-4 provider=openai model=gpt-4 base_url=https://api.openai.com/v1
[chat] 使用模型: 未选择模型中心配置，回退到 backend/.env 的 AI_MODEL_*
```

**缓存**：`model_factory` 的实例缓存 key 里含 `provider / api_key / base_url / model_name`，
所以切换模型会拿到不同的 ChatModel 实例（不会串用上一个模型的连接池）。

**约束**：模型中心的 `provider` 白名单与 `model_factory._PROVIDERS` 一致，
所以模型中心里配的模型都能被 AgentScope 构建。

## 5. 实现要点

| 决策 | 原因 |
|------|------|
| 每次请求新建 `Agent`，但注入持久化的 `state` | Agent 的上下文跟着 state 走；新建 Agent + 注入旧 state = 干净的多轮 |
| `ChatModel` 按配置缓存复用 | 模型对象本身无会话状态，复用可让 HTTP 连接池生效。缓存 key 含 `provider/api_key/base_url/model_name` + `stream` 标记，所以切换模型不会串用上一个的实例 |
| 流式时模型 `stream=True` | 非流式模型只能一次性拿到完整结果，拿不到增量 |
| 业务失败抛 `BizException` | 由 `error_handler` 统一转 `{ok:false, message}` |
| 错误分两类处理 | AgentScope 上游报错可能**抛异常**，也可能把错误写进 `finished_reason` / `error`，两种都要兜住 |

### 环境坑：httpx2 的 brotli 解码 bug

`anthropic` / `openai` SDK 底层用的是 `httpx2`。它的 `BrotliDecoder` 对 C 版 `Brotli`
包会调用 `process(data, output_buffer_limit=...)`，而 `process()` 不接受这个关键字参数 →
**一旦服务端用 br 压缩响应，流式读取直接 `TypeError: process() takes no keyword arguments`**。

规避方式（见 `model_factory.py` 的 `_NO_BROTLI`）：给走 httpx2 的 provider 统一带上
`default_headers={"Accept-Encoding": "gzip, deflate"}`，不让服务端用 br 压缩
（gzip / deflate / zstd 的解码器都没有这个问题）。

> 若想在环境层面根治，装 `brotlicffi` 即可（它提供 `decompress(data, output_buffer_limit=...)`），
> 但那会影响整个 Python 环境（openai SDK 也走 httpx2），本项目选择在自己的模块里规避。

## 6. 配置项（全部来自 `backend/.env`）

> 这些是**兜底**配置：只有在没选模型中心里的模型（或模型中心一条模型都没有）时才生效。

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `AI_MODEL_PROVIDER` | `openai` | 模型 API：`openai`(兼容) / `dashscope` / `anthropic` / `deepseek` / `moonshot` / `minimax` / `gemini` / `volcengine` / `xai` / `ollama` |
| `AI_MODEL_API_KEY` | 空 | 模型 API Key。`ollama` 不需要 |
| `AI_MODEL_BASE_URL` | 空 | 接口地址，留空用官方地址。OpenAI 兼容一般要带 `/v1` |
| `AI_MODEL_NAME` | `gpt-4o-mini` | 模型名 |
| `AI_MODEL_CONTEXT_SIZE` | `128000` | 上下文窗口 |
| `AI_MODEL_MAX_TOKENS` | `2048` | 单次回复最大 token（目标 API 不支持该参数时自动忽略） |
| `AI_MODEL_TEMPERATURE` | `0.7` | 采样温度（目标 API 不支持该参数时自动忽略） |
| `AI_ENABLE_BASH_TOOL` | `false` | 是否给 Agent Bash（跑脚本）。默认关闭，原因见 §3 |
| `AI_AGENT_NAME` | `AIQE-Assistant` | 智能体名 |
| `AI_AGENT_SYSTEM_PROMPT` | 见 `.env.example` | 智能体系统提示词 |

**当前实际配置**（本机 `backend/.env`）：MiniMax 走 Anthropic 兼容接口 ——
`AI_MODEL_PROVIDER=minimax`、`AI_MODEL_BASE_URL=https://api.minimaxi.com/anthropic`、
`AI_MODEL_NAME=MiniMax-M3`。

正常情况下换模型在「模型中心」页面上配，不用动 `.env`（见 §4）。

## 7. 文件结构

```
app/modules/chat/
├── SPEC.md          # 本文件
├── router.py        # POST /chat、POST /chat/stream、DELETE /sessions/{id}
├── schemas.py       # ChatReq
├── model_factory.py # 按配置构建 ChatModel（provider 注册表 + 实例缓存）
├── service.py       # 组装 Agent、跑一轮（一次性 / SSE 两种出口）
├── session_store.py # AgentState 的读写（chat_sessions 表）
└── workspace.py     # 项目工作空间工具集 + 路径边界
```

跨模块依赖：chat → model_center（取模型配置，见 §4），是单向的。

## 8. 测试

`tests/test_chat.py`（14 个）+ `tests/test_chat_session.py`（14 个）+ `tests/test_chat_model.py`，
用假的 `ChatModel`（不联网、不消耗模型额度）覆盖：

- 正常对话 / 未登录 / 入参非法 / 上游报错 / 没配 Key / provider 配错
- 流式：逐段 delta + done / 401 / 422 / error 事件
- **会话**：返回 session_id / 同会话接上下文 / 换会话无上下文 / 落库 / 按用户隔离
- **工作区**：没项目无工具 / 有项目挂文件工具 / Bash 默认不给、开关打开才给
- **路径边界**：目录内放行、目录外拒绝、命令越界拒绝、glob 模式放行但绝对 glob 拦截
- **模型选择**：带 model_id 用那一条 / 不带用默认模型 / 模型中心为空回退 .env / model_id 不存在报错

## 9. 本期不做

- ❌ 会话列表 / 会话改名 / 会话删除的界面（后端接口已就绪）
- ❌ Bash 的执行审批（人工确认后再跑）
- ❌ 工作区外的文件访问
- ❌ 模型的"连接测试"（在模型中心点一下就试通）
