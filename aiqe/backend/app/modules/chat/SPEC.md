# chat 模块规范（AgentScope 对话接入）

> 目标：让 AIQE 测试平台具备基础对话能力。
> 能力：一问一答 + 流式返回 + **会话状态（真多轮）** + **项目工作空间绑定** + **模型选择** + **智能体选择**。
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
  "model_id": "可选：模型中心的模型配置 id（见 §4）",
  "agent_id": "可选：智能体 id（见 §5）",
  "knowledge_paths": "可选：选中的知识库文件夹（见 §3.3）"
}
```

响应（沿用平台统一格式 `{ok, message, data}`）：

```json
{
  "ok": true,
  "message": "回复成功",
  "data": {
    "reply": "...",
    "model": "MiniMax-M3",
    "session_id": "be38a30d...",
    "agent": "接口智能体",
    "workspace": "D:/Code/.../APP项目-拉拉货",
    "record_dir": "D:/Code/.../APP项目-拉拉货/.aiqe/agents/agent_20261027145924"
  }
}
```

`data.agent` 是本次实际用的智能体名；没选智能体时是空串。
`data.workspace` 是本次的工作目录（文件工具的根目录，恒为项目工作空间）；
`data.record_dir` 是对话归档目录（没选智能体 = 空串）。

### POST /api/chat/stream —— 流式问答（SSE）

请求体同上。响应 `Content-Type: text/event-stream`，每帧一行 `data: <json>`，以空行分隔：

```json
{"type": "start", "model": "MiniMax-M3", "session_id": "be38a30d...", "agent": "接口智能体",
 "workspace": "D:/Code/.../APP项目-拉拉货",
 "record_dir": "D:/Code/.../APP项目-拉拉货/.aiqe/agents/agent_20261027145924"}
{"type": "delta", "content": "增量文本"}
{"type": "done"}
{"type": "error", "message": "错误信息"}
```

**鉴权失败不会走 SSE**：鉴权在开流之前完成，401 / 422 返回的是普通 JSON。

> 为什么用 POST 而不是 GET：`EventSource` 不能自定义请求头，带不了 `Authorization`；
> 前端用 `fetch` + `ReadableStream` 手动解析 SSE，token 放请求头更安全
> （放 URL 里会被网关 / 访问日志记下来）。

**装配失败走 error 事件**：智能体不存在、绑定的模型被删了这类问题发生在开流之后，
所以转成 `{"type": "error", "message": "..."}` 帧，而不是把连接打断
（打断的话前端只看到「流式连接中断」，看不到原因）。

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

### 选了智能体 → 工作空间**不变**，对话记录归档到智能体自己的目录

**文件工具的根目录恒为项目工作空间** —— 选了智能体也不换。
智能体带的是**能力**（绑定模型 / Skill / MCP / 系统提示词），不是工作目录。

| 情况 | 文件工具的根目录 | 对话归档目录 |
|------|------------------|--------------|
| 没选智能体 | 项目工作空间 | 空串（不归档） |
| 选了智能体 | 项目工作空间 | 智能体自己的目录 `<项目工作空间>/.aiqe/agents/agent_<时间戳>/` |

归档目录由 `agent_runtime.AgentRuntime.agent_dir` 给出（取不到就不归档）。

> Skill / MCP 从**项目工作空间**加载（`.aiqe/skills/`、`.aiqe/mcp/`）——
> 它们是项目级资源。

### 对话归档（`chat/record_store.py`）

选了智能体时，每轮对话结束后把**对话全文**落盘到该智能体自己的目录：

```
<项目工作空间>/.aiqe/agents/agent_<时间戳>/
├── conversation.md        # 该智能体的全部会话归档（人读）
├── messages.json          # 同上（结构化：role / content / 时间 / 用量 / 工具调用）
└── sessions/
    └── <session_id>/
        ├── conversation.md   # 单个会话的全文（不会被别的会话覆盖）
        └── messages.json
```

| 规则 | 说明 |
|------|------|
| 写盘时机 | `chat()` / `chat_stream()` 里，**保存会话状态之后**；流式是 `done` 帧之前 |
| 失败路径不写 | 模型报错 / 流中断时也不写（那里同样不落库状态，写了会「文件里有、库里没有」） |
| 整体重写 | 用 `AgentState.context`（本来就含完整多轮上下文）重写，**幂等**、不重复 |
| 合并版 | 根目录两个文件 = 该智能体所有会话的合并版，重写某个会话后重新合并 |
| 失败不影响对话 | 整个归档包在 try/except 里，失败只记日志 |
| 目录被删 | `mkdir(parents=True, exist_ok=True)` 补建 |
| 删会话 | **不删**归档文件（归档是持久记录，用户自己删目录） |

**路径安全**：`session_id` 是**客户端传的**（`ChatReq.session_id` 只限长、不限字符），
不能直接拼进路径 —— `record_store.safe_session_id()` 会把它规整成
`[0-9A-Za-z_-]`（其余换 `_`，发生替换就追加原值的 sha1 前 8 位，截断到 64），
所以 `../../evil` 只会落到 `<智能体目录>/sessions/______evil_<hash>/`。

### 工具与权限边界

| 工具 | 说明 |
|------|------|
| Read / Write / Edit / Glob | 文件读写，路径**必须**在项目工作空间目录内 |
| Grep | 按内容搜索，依赖本机的 `rg`（ripgrep）；没装就不给这个工具 |
| Bash | 跑脚本，**默认给**（`.env` 的 `AI_ENABLE_BASH_TOOL`，默认 `true`，见下） |

**路径限制由后端强制**（`ProjectBackend`）：所有文件操作先过一遍
`resolve_path()`，越出项目目录直接抛 `WorkspaceAccessError`。
Bash 的命令行也会扫一遍：出现 `..` 或越界的绝对路径就拒绝。

**Bash 默认打开**（`.env` 的 `AI_ENABLE_BASH_TOOL`，默认 `true`）：
平台的定位就是让智能体驱动本机的测试工具链（`huace-web-record` /
`huace-mitmproxy-record` / `huace-api-cli` / `inspect_recording.py` …）——
关掉的话技能里的命令行步骤一步都跑不了，智能体只能让你自己去终端敲。

⚠️ Bash 不是操作系统级沙箱 —— 它跑的是服务器上的真实进程、继承运行账号的全部权限，
路径拦截只是启发式（命令可以变形绕过）。**默认打开是平台定位带来的取舍**，
真要收回就把 `AI_ENABLE_BASH_TOOL` 设成 `false`。
平台仍然拦得住：危险命令模式、敏感路径、命令替换注入、越界路径（详见 §3.1）。

**glob 模式不是路径**：`**/*`、`sub/*` 这类模式里的 `/*` 不是绝对路径，
守卫按「通配符之前的字面前缀」判断，所以 `**/*` 能用、`/etc/*` 会被拦。

### 3.1 工具权限：无人值守模式（DONT_ASK）

AgentScope 的 `Agent` 默认用 `PermissionMode.DEFAULT`：只读工具自动放行，
但 **Write / Edit / Bash** 的 `check_permissions` 返回 `PASSTHROUGH`，
最后落到模式兜底 = **ASK**（`agentscope/permission/_engine.py::_check_default` 第 6 步）。

**ASK 在 Web 聊天里是致命的**：AgentScope 命中 ASK 后会把工具调用停在
`ToolCallState.ASKING` 并 yield `RequireUserConfirmEvent`（`_agent.py::_execute_tool_call`），
而**没有人能点确认** —— 本轮回复就停在半截（`finished_reason=INTERRUPTED`，
不是 `ERROR`，所以连报错都没有）。

更糟的是这份「停住」的状态会被存进 `chat_sessions.state_json`，
下一轮 `AgentState.get_awaiting_tool_calls()` 从尾条 assistant 消息里找出那条
`ASKING` 记录，`_check_incoming_event(None)` 直接抛
`ValueError: Agent is waiting for N tool calls ... but received no event.`
—— **整个会话从此每一轮都立刻失败**（模型请求都发不出去）。

所以本模块**不用 DEFAULT**，改用：

| 配置 | 值 | 作用 |
|------|-----|------|
| `state.permission_context.mode` | `PermissionMode.DONT_ASK` | 引擎保证**永不返回 ASK**（所有 ASK 一律转 DENY） |
| `state.permission_context.working_directories` | `{<项目工作空间>: AdditionalWorkingDirectory(path=..., source="session")}` | 工作目录内的写自动放行 |

`DONT_ASK` 相对 `ACCEPT_EDITS` 的差别只有一处：**工作区之外的写**。
`ACCEPT_EDITS` 在那里仍然会 ASK（照样挂死），`DONT_ASK` 则是 DENY ——
**拒绝原因会作为工具结果回喂给模型**，模型能改道，会话不会死。

| 场景 | DEFAULT（改之前） | DONT_ASK（现在） |
|------|------------------|-----------------|
| 工作区内 Write / Edit | ASK → 挂死 | **ALLOW**，直接执行 |
| 工作区内写 `.env` 等敏感文件 | ASK → 挂死 | DENY（安全检查不可绕过），理由回喂模型 |
| 工作区外 Write | ASK → 挂死 | DENY，理由回喂模型 |
| 只读工具（Read / Glob / Grep / Skill） | ALLOW | ALLOW |

**路径边界没变**：真正的拦截仍然在 `ProjectBackend.resolve_path()`（越界直接抛
`WorkspaceAccessError`）。`working_directories` 只是 AgentScope 那一层的放行范围，
两边叠加 —— 权限层放行的范围**不会超过**后端强制的边界。

**顺带的行为变化**：`AI_ENABLE_BASH_TOOL=true` 时，Bash 在 DEFAULT 下是「一调就挂起」
（所以之前根本没法用）；现在改成 —— **显式开启 Bash 就放行 Bash 工具本身**
（`allow_rules["Bash"]` 加一条工具级规则，`rule_content=None` = 整条放行）。

只挂工具不放行权限是没用的：DONT_ASK 下 `huace-web-record record <url>` 这种命令
既不是只读、也不是文件操作，会落到模式兜底 = DENY，智能体只会看到「权限被拒绝」。

**放行的是工具级规则，但 AgentScope 的安全检查在 allow 规则之前跑**，所以下面这些仍然被拒：

| 检查 | 拦什么 |
|------|--------|
| 危险命令模式 | `rm -rf` / `sudo rm` / `dd` / `mkfs` / `format` / `chmod 777` / `chown -R` / `kill -9` |
| 敏感路径 | `.ssh` / `.git` / `.vscode` / `.idea` / `.env` / `.bashrc` / `.npmrc` … |
| 命令替换注入 | `$(...)` / `` `...` `` / `<(...)` / 循环与条件结构 |
| 越界路径 | `..`、工作区外的绝对路径（`ProjectBackend._guard_command`） |

> `permission_context` 是 `AgentState` 的字段，跟着状态一起落库；
> 每轮 `prepare_run()` 都会重新写一遍（项目切换时不会留下上一个项目的工作目录）。

### 3.1.1 命令行路径守卫的两个坑（`chat/workspace.py`）

`ProjectBackend._guard_command` 扫命令里的绝对路径，但它**不能**把下面这些误判成路径：

| 写法 | 曾经的问题 | 现在 |
|------|-----------|------|
| `huace-web-record record http://novel.hctestedu.com` | `//novel.hctestedu.com` 被当成绝对路径 → 命令被拒 | URL 整段抹掉再校验（`file://` 除外 —— 那是真路径） |
| `start "" /min huace-web-record record <url>` | `/min` 被当成 POSIX 绝对路径 → 命令被拒 | Windows 上 `/xxx`（纯字母、≤12 位）当命令行开关放行；POSIX 上仍然当路径拦 |

Windows 的开关只在 Windows 上放行 —— POSIX 里 `/etc/passwd` 就是路径，必须拦。

### 3.1.2 Windows 上命令的引号与编码（`ProjectBackend._write_shell_script`）

AgentScope 的 Bash 工具用 `cmd /c <整条命令>` 跑命令，这里有两个 Windows 特有的坑：

**① 引号被吃掉**。Python 的 `list2cmdline` 把命令里的 `"` 转义成 `\"`，
而 cmd **只认 `^` 转义、不认反斜杠**：

| 命令 | 实际执行 |
|------|---------|
| `echo "hello world"` | 输出 `\"hello world\"` —— **带引号的参数全废** |
| `start "" /min xxx` | 空标题被拆成两个 `\` → start 去找一个叫 `\` 的程序 → **弹「Windows 找不到 '\\' 文件」的窗，并且卡住**（Bash 调用一直等这个窗被关掉） |

**② 中文只能二选一**。cmd 读 .cmd 用的是**控制台代码页**（中文 Windows 是 GBK）：
文件写 UTF-8 → 中文**输出**对但中文**路径参数**找不到（`AI-信息采集` 直接找不到）；
文件写 GBK → 中文路径对但输出是 GBK 字节、按 UTF-8 解码就是乱码。

**做法**：把命令**原样**写进临时 `.cmd` 文件（UTF-8 + CRLF），文件头写两行

```
@echo off
chcp 65001 > nul
```

再 `cmd /c <文件>` 执行 —— cmd 自己解析文件内容，引号语义完全正确，
代码页切到 UTF-8 后中文路径和中文输出**同时正确**。跑完删掉临时文件。

> `.cmd` 必须是 **CRLF** 换行 —— LF 会让 cmd 解析错位（整行被当成一条命令）。

### 3.1.3 常驻前台进程要用 `start` 后台启动

`huace-web-record record <url>` / `huace-mitmproxy-record record` 都是**常驻前台进程**
（打开浏览器后等人操作）。AgentScope 的 Bash 工具最长 **600 秒**，超时会把进程杀掉。

所以系统提示词里明确要求：**Windows 上用 `start "" /min <命令>` 后台启动** ——
命令立刻返回，进程在新的最小化控制台里继续跑。

### 3.2 悬空工具调用必须收尾（`chat/session_store.py`）

权限改成 DONT_ASK 之后，**新会话不会再产生 ASKING**；但库里可能还留着
**改之前**写下的脏数据（`chat_sessions.state_json` 里带 `ASKING` 的会话）。
所以在 `session_store` 的读写两端各收一次尾：

```python
close_parked_tool_calls(state)   # session_store.py
```

它做两件事（**顺序不能反**）：

1. 把尾条 assistant 消息里**没有对应结果的**工具调用 `state` 置成
   `ToolCallState.FINISHED`（`ToolCallState` 没有 `failed` 这个值）
2. 追加一条 `ToolResultBlock(id=..., name=..., output=..., state=INTERRUPTED)`

**第 2 步不能省**：只改 state 的话，这条 assistant 消息就带着「有 tool_calls 却没有
tool 结果」发给模型，OpenAI 兼容网关会直接报
`tool_calls must be followed by tool messages`（HTTP 400）——
把「挂死」换成「400」，问题没解决。
AgentScope 自己的 `Agent._close_unfinished_tool_calls` 也是这个套路。

收尾**不按智能体名过滤**：`get_awaiting_tool_calls()` 是按名字查的（换智能体就不抛
ValueError 了），但「消息结构坏了」跟名字无关 —— 任何一条尾条 assistant 消息里的
悬空工具调用都要收。

### 3.3 知识库注入（对话页勾选了知识库文件夹）

请求带 `knowledge_paths`（相对「AI-知识库」根的路径列表）时，
后端把这些文件夹的**路径**追加到用户消息后面，一并发给智能体。

```
UserMsg("金卡会员的借阅期限是多久？\n\n
         任务执行需要参考以下知识库内容：
             1. D:/Code/.../APP项目-拉拉货/AI-知识库/需求文档
             2. D:/Code/.../APP项目-拉拉货/AI-知识库/接口文档
         请优先读取并依据上述知识库中的相关内容完成任务；引用结论时注明来源文件。")
```

| 规则 | 说明 |
|------|------|
| 注入的是**路径**，不是内容 | 智能体自己去 Read 那些文件 —— **不向量化 / 不建索引 / 不分块** |
| 追加在**用户消息**后面 | 不是系统提示词（产品要求「附加到用户输入上一并发送」） |
| 追加时机 | `prepare_run()` 里，`/技能` 命令解析**之后**（命令前缀要先摘掉） |
| 没传 / 传空数组 | **不注入**，行为与原来完全一致 |
| 路径非法 | 跳过该条（记 warning），不影响对话 —— 文件夹可能刚被删掉 |
| 依赖 | `knowledge_context` 模块（见该模块的 SPEC.md）；知识库根目录定义在 `knowledge` 模块 |

解析、路径安全、注入文本的具体规则都在
`app/modules/knowledge_context/SPEC.md`，本模块只负责调用。

日志：

```
[chat] 注入知识库: 需求文档
```

### 3.4 跨会话长期记忆（选了智能体时）

选了智能体 → 给它挂上 AgentScope 的 `AgenticMemoryMiddleware`，
记忆文件落在**该智能体自己的工作空间**里：

```
<项目工作空间>/.aiqe/agents/agent_<时间戳>/Memory/
├── MEMORY.md     # 索引（每次对话都进系统提示词）
└── user_x.md     # 一条记忆一个文件（YAML frontmatter + 正文）
```

| 规则 | 说明 |
|------|------|
| 目录**稳定** | `agent_<时间戳>` 是建智能体时写进 `agent_configs.workspace_path` 的，不会每次会话重新生成 |
| 隔离 | 不同智能体 → 不同目录 → 记忆互不串 |
| 工具 | Read / Write / Edit（文件工具的 backend 显式放行 Memory 目录） |
| 权限 | 记忆目录进 `permission_context.working_directories` → 目录内的写自动放行 |
| 提示词 | 系统提示词**末尾**追加「长期记忆使用约定」（字段 / 三段式正文 / 索引行格式） |
| 没选智能体 | 不装配 —— 默认对话行为完全不变 |
| 依赖 | `agent_memory` 模块（见该模块的 SPEC.md）；本模块只负责调用 |

装配入口是一行：

```python
memory = agent_memory.bind(runtime.agent_dir if runtime is not None else "", state)
```

然后：
- `memory.middleware` → 挂到 `Agent(middlewares=[...])`
- `memory.memory_dir` → `build_toolkit(extra_roots=[...])` + 白名单
- `memory.instructions` → 追加到系统提示词末尾

日志：

```
[chat] 装配长期记忆: dir=C:/.../agent_20261030120000/Memory
```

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

## 4.1 智能体选择（对接「智能体中心」）

请求带了 `agent_id` 时，按「智能体中心」的配置装配 Agent：

| 装什么 | 从哪来 | 装配成 |
|--------|--------|--------|
| 模型 | 智能体绑定的 `model_id` | 传给 `model_factory.build_model` |
| Skill | 智能体绑定的 Skill 名称列表 | `Toolkit(skills_or_loaders=...)` |
| MCP | 智能体绑定的 MCP 名称列表 | `Toolkit(mcps=...)` |
| 系统提示词 | 智能体的 `system_prompt` | Agent 的 `system_prompt` |

装配逻辑在 **`app/modules/agent_runtime/`**（另一个模块），本模块只负责调用。

### 取值优先级

| 情况 | 用的模型 |
|------|----------|
| 智能体绑了模型 | 智能体绑的那条（**不看**请求里的 `model_id`） |
| 智能体没绑模型 | 请求里的 `model_id` → 模型中心默认模型 → `.env` 的 `AI_MODEL_*` |

绑定的模型被从模型中心删了 → 抛业务异常「该智能体绑定的模型已不存在，
请到智能体中心重新绑定」，**不静默换模型**。

### 系统提示词

```
智能体自己的 system_prompt（没填 → 平台默认 AI_AGENT_SYSTEM_PROMPT）
  + 工作空间说明（绑了 project_id 且目录存在时）
  + 对话归档说明（选了智能体时：记录写到哪个目录）
  + 语言要求（平台自己追加，放最后）
```

**语言要求为什么必须由平台追加**：智能体自己的 `system_prompt` 是**整个替换**平台默认提示词的
（不是叠加）。而「请用中文回答」原本只写在 `AI_AGENT_SYSTEM_PROMPT` 里 ——
一选智能体它就被丢掉了，表现为**智能体满篇英文**（模型自带的助手人格默认说英文）。

所以 `AI_REPLY_LANGUAGE`（默认 `简体中文`）由平台在最后单独追加，
对默认对话和**所有**智能体都生效；留空则不强制，由智能体自己的提示词决定。
追加在最后是因为模型对提示词末尾的指令权重最高。

> 老会话的上下文里全是英文回复时，模型可能顺着上下文继续说英文 ——
> 改完提示词后**建议开新会话**验证。

### 资源失效

绑定的 Skill 被删了 / MCP 配置坏了 → **跳过**（不打断对话），
并打一条 warning 日志。前端展示的 Skill 数 / MCP 数是**绑定数**（不是实际生效数）。

### 生命周期

有状态的 MCP（STDIO）会起子进程：

- 构造 `Toolkit` 之前必须 `connect()`（`Toolkit` 会检查，没连就抛 `ValueError`）
- 对话结束后必须 `close()` —— 由 `prepare_run` 的 `finally` 负责

### 日志

每次发消息都会打（**不打 Key**），用来确认「换智能体 → 能力跟着变」：

```
[chat] 使用模型: id=m261024203055123 name=GPT-4 provider=openai model=gpt-4 base_url=...
[chat] 使用智能体: id=ag261026222419397 name=接口智能体 | 绑定模型=m261024203055123 | 实际模型=gpt-4 | Skill=huace-pc-testpoint、huace-pc-case-generator | MCP=web-mcp | 归档目录=D:/.../.aiqe/agents/agent_20261026222419
[chat] 智能体绑定的资源已失效: skill=xxx mcp=yyy
[chat.records] 对话已归档: agent=接口智能体 session=be38a30d... 文件数=4
```

### 跨项目

智能体按项目隔离：拿别的项目的智能体 id 来用 → 按「不存在」处理（404）。

### 会话上下文

切换智能体**会**换一段对话（和切换模型不一样）——
智能体决定了对话的**归档目录**（对话全文存到它自己的目录）和用哪些能力，
跨智能体复用同一段上下文会把记录写错地方。
前端的行为：切换智能体 → 清空当前对话 → 下一次发消息时开一条新会话
（会话记录见 `app/modules/agent_sessions/SPEC.md`）。

`session_id` 就是会话记录里的 `acpSessionId` —— 前端先建会话（拿到它），
再带着它发消息，多轮上下文就靠它接上。

## 4.2 调用失败要**快速**暴露

模型不可用时（最常见：网关上没给这个模型配渠道 → 503 `model_not_found`），
用户等 8 秒才看到报错是不可接受的。这里的处理有两条：

### 1. 只留一层重试

AgentScope 的 `ChatModelBase` 默认 `max_retries=3`，而 anthropic / openai SDK
**自己还会重试 2 次** —— 两层**叠乘**，一次失败会打
`4 × 3 = 12` 次注定失败的请求（实测：12 次请求 ≈ 8 秒）。

所以走 httpx2 的 provider 一律把 **SDK 自带的重试关掉**（`max_retries=0`），
只留 AgentScope 这一层，且默认只重试 1 次（`AI_MODEL_MAX_RETRIES`）。

| 层 | 原来 | 现在 |
|----|------|------|
| SDK 内部 | 2 次 | **0 次** |
| AgentScope | 3 次 | **1 次**（可配） |
| 合计请求数 | 12 | **2** |

### 2. 报错翻译成人话

网关的原始报错是一大坨 JSON：

```
Error code: 503 - {'error': {'code': 'model_not_found', 'message': 'No available channel for model MiniMax-M2.7 ...'}}
```

用户看不懂也不知道该干什么。`service._model_error_message()` 把它换成可操作的提示：

```
模型「MiniMax-M2.7」在网关上没有可用通道（model_not_found）。
请到「模型中心」换一条可用的模型，或在网关上给该模型配置渠道。
```

走 httpx2 的 provider 还会带 `timeout`（`AI_MODEL_TIMEOUT`）——
网关挂住时不要无限等。

## 5. 实现要点

| 决策 | 原因 |
|------|------|
| 每次请求新建 `Agent`，但注入持久化的 `state` | Agent 的上下文跟着 state 走；新建 Agent + 注入旧 state = 干净的多轮 |
| `ChatModel` 按配置缓存复用 | 模型对象本身无会话状态，复用可让 HTTP 连接池生效。缓存 key 含 `provider/api_key/base_url/model_name` + `stream` 标记，所以切换模型不会串用上一个的实例 |
| 流式时模型 `stream=True` | 非流式模型只能一次性拿到完整结果，拿不到增量 |
| 业务失败抛 `BizException` | 由 `error_handler` 统一转 `{ok:false, message}` |
| 错误分两类处理 | AgentScope 上游报错可能**抛异常**，也可能把错误写进 `finished_reason` / `error`，两种都要兜住 |
| 智能体的装配逻辑单独放 `agent_runtime` | chat 只管「跑对话」，「把配置翻译成 AgentScope 对象」是另一件事；依赖单向无环 |
| MCP 客户端在 `finally` 里关 | STDIO 的 MCP 会起子进程，对话结束必须关，否则一直挂着 |
| 权限用 `DONT_ASK`（不是 DEFAULT / ACCEPT_EDITS） | Web 聊天没有人能点「确认」，ASK = 挂死 = 会话报废（见 §3.1） |
| 状态读写两端都收尾悬空工具调用 | 改之前写下的脏状态还在库里，读的时候收一次、写的时候收一次（见 §3.2） |
| 录制工具由 `record_center` 模块提供 | 抓包录制是**常驻前台进程**，Bash 工具最长 600 秒必杀；界面录制（web-record）走 Bash + `start` 后台启动 |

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
| `AI_MODEL_MAX_RETRIES` | `1` | 模型调用失败的重试次数（0 = 不重试）。**SDK 自带的那层重试已关掉**（见 §4.2），这里是唯一一层 |
| `AI_MODEL_RETRY_DELAY` | `1.0` | 两次重试之间的间隔（秒） |
| `AI_MODEL_TIMEOUT` | `60.0` | 单次模型请求超时（秒）—— 网关挂住时不要无限等 |
| `AI_ENABLE_BASH_TOOL` | `true` | 是否给 Agent Bash（跑脚本）。默认**打开** —— 智能体要驱动本机的测试工具链；设 `false` 收回。原因见 §3 |
| `AI_AGENT_NAME` | `AIQE-Assistant` | 智能体名 |
| `AI_AGENT_SYSTEM_PROMPT` | 见 `.env.example` | 智能体系统提示词（**只在没选智能体时用**） |
| `AI_REPLY_LANGUAGE` | `简体中文` | 对话回复语言。平台单独追加，对所有智能体生效；留空 = 不强制 |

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
├── record_store.py  # 对话全文的落盘（智能体目录下的 md / json）
└── workspace.py     # 项目工作空间工具集 + 路径边界
```

跨模块依赖（单向，无环）：

- chat → model_center（取模型配置，见 §4）
- chat → agent_runtime（装配智能体，见 §4.1）
- chat → agent_memory（跨会话长期记忆，见 §3.4）
- chat → record_center（挂录制工具，见 `record_center/SPEC.md`）
- chat → knowledge_context（知识库注入，见 §3.3）

> `record_store` 只依赖 stdlib + `agentscope`（路径全由调用方传入），
> 所以它放在 chat 模块里也不会引入循环依赖；
> 将来要做「查看 / 下载归档」的接口时，再提升为 `app/modules/chat_records/` + registry 注册。

## 8. 测试

`tests/test_chat.py`（14 个）+ `tests/test_chat_session.py`（14 个）+ `tests/test_chat_model.py`
+ `tests/test_chat_agent.py`（智能体选择）+ `tests/test_chat_records.py`（对话归档）
+ `tests/test_chat_permission.py`（工具权限与悬空调用收尾）
+ `tests/test_agent_memory.py`（跨会话长期记忆，见 `agent_memory/SPEC.md`）
+ `tests/test_chat_kb.py`（知识库注入，见 `knowledge_context/SPEC.md` §6），
用假的 `ChatModel`（不联网、不消耗模型额度）覆盖：

- 正常对话 / 未登录 / 入参非法 / 上游报错 / 没配 Key / provider 配错
- 流式：逐段 delta + done / 401 / 422 / error 事件
- **会话**：返回 session_id / 同会话接上下文 / 换会话无上下文 / 落库 / 按用户隔离
- **工作区**：没项目无工具 / 有项目挂文件工具 / Bash 默认给、开关关掉才不给
- **路径边界**：目录内放行、目录外拒绝、命令越界拒绝、glob 模式放行但绝对 glob 拦截
- **模型选择**：带 model_id 用那一条 / 不带用默认模型 / 模型中心为空回退 .env / model_id 不存在报错
- **智能体选择**：不选走默认 / 选了用它的模型和提示词 / 装绑定的 Skill 和 MCP /
  资源失效跳过 / 跨项目 404 / 绑定的模型被删报错 / 流式 start 带智能体名 /
  **工作目录恒定**：选了智能体 → 文件工具根目录仍是项目目录（归档目录才是它的目录）
- **对话归档**：选了智能体 → md / json 落盘 / 多会话各自存档 + 根目录合并版 /
  同会话不重复 / 不选智能体不归档 / 归档失败不影响对话 / session_id 不能穿越目录 /
  响应与 SSE start 帧带回工作目录和归档目录
- **工具权限**（`tests/test_chat_permission.py`）：
  权限模式 = DONT_ASK / 工作目录已挂上 / 工作区内写自动放行 / 敏感文件与工作区外一律
  DENY（不是 ASK）/ **工作区内的写不会被挂起** / 被拒的调用把理由回喂给模型 /
  库里遗留的 ASKING 状态下一轮自愈 / 收尾后落库的状态里不再有 asking /
  收尾后的上下文能被 formatter 正常格式化 / 报错文案是人话
- **录制工具**（`tests/test_record_center.py`）：启停 / 状态 / 批次目录计算 /
  工具固定 ALLOW 权限 / 输出目录越界被拒 / 重复启动被拒 / 工具已挂进 Toolkit

## 9. 本期不做

- ❌ 会话改名 / 会话搜索（会话列表、恢复、停止、删除已在 `agent_sessions` 模块做好）
- ❌ 工具调用的**人工确认**界面（权限已按无人值守处理，见 §3.1；要做交互式审批再单独开一期）
- ❌ 工作区外的文件访问
- ❌ 模型的"连接测试"（在模型中心点一下就试通）
