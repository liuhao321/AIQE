# agent_runtime 模块规范（智能体运行时）

> 目标：把「智能体中心」的一条配置，装配成 AgentScope 能直接用的零件。
> 范围：**只做装配**，不跑对话（跑对话是 `chat` 模块的事）。

## 1. 为什么单独一个模块

「智能体中心」（`agent_center`）负责**存配置**，「对话」（`chat`）负责**跑对话**，
中间这一步「把配置翻译成 AgentScope 的对象」两边都不该管，所以独立成模块。

```
agent_center  ──配置──▶  agent_runtime  ──零件──▶  chat
（存）                    （装配）                  （跑）
```

依赖方向**单向、无环**：

```
agent_runtime → agent_center / model_center / skill_center / mcp_center
chat          → agent_runtime
```

> 本模块**没有 router**，所以不在 `app/modules/registry.py` 里注册
> （注册表聚合的是各模块的 HTTP 路由，agent_runtime 不对外提供接口）。

## 2. 装配什么

智能体（`agent_configs` 的一行）= 四件事：

| 配置 | 字段 | 装配成 | 代码 |
|------|------|--------|------|
| 绑定的模型 | `model_id` | 模型中心的配置 dict | `model_center.service.resolve_for_chat` |
| 绑定的 Skill | `skills`（名称数组） | `agentscope.skill.Skill` 列表 | `skills.build_skills` |
| 绑定的 MCP | `mcp_clients`（名称数组） | `agentscope.mcp.MCPClient` 列表 | `mcp.build_mcp_clients` |
| 系统提示词 | `system_prompt` | 一段提示词 | 本模块 |

**模型优先级**：智能体绑了模型 → 用它的；没绑 → 退回请求里的 `model_id`；
再没有 → 模型中心的默认模型；再没有 → `backend/.env` 的 `AI_MODEL_*`。

**绑定的模型被删了** → 抛业务异常「该智能体绑定的模型已不存在，请到智能体中心重新绑定」，
**不静默换模型** —— 换了模型等于换了个人，行为不该被悄悄改掉。

## 3. Skill 的装配

Skill 中心存的是 `<workspace>/.aiqe/skills/<name>/SKILL.md`（YAML frontmatter + 正文）。

AgentScope 的 `Skill` 是**数据类**（`name` / `description` / `dir` / `markdown` / `updated_at`），
不是「加载器」，所以这里直接构造对象，**只装智能体绑定的那些**（项目里没绑的技能一律不装）。

> **为什么不直接用 AgentScope 的 `LocalSkillLoader`**：
> 它要求 frontmatter 里同时有 `name` 和 `description`，缺 `description` 就跳过；
> 而 Skill 中心允许说明为空（会写成 `description: ''`），直接用会让绑定的技能「凭空消失」。
> 这里复用 Skill 中心的解析（`get_skill`）—— 说明为空时它会回退到正文首行摘要，
> 保证「绑了就一定装得上」。

装配后 AgentScope 会自动做两件事：

1. 往系统提示词里追加一段「可用技能清单」（名称 + 说明 + 目录）
2. 注册「Skill 查看器」工具 —— Agent 先用它读完整说明，再按说明去用别的工具

**Skill 不是工具**，Agent 不能直接调用它。

技能被删了（绑定记录还在）→ 跳过并记进 `missing_skills`，不影响其它能力。

## 4. MCP 的装配

MCP 中心存的是「一个文件一个服务」：`<workspace>/.aiqe/mcp/<name>.json`

```json
{"mcpServers": {"<name>": {"command": "npx", "args": ["-y", "xxx"], "env": {}}}}
{"mcpServers": {"<name>": {"url": "https://.../mcp", "headers": {}}}}
```

对应 AgentScope 的两种连接方式：

| 配置 | 连接方式 | 生命周期 | 说明 |
|------|----------|----------|------|
| 有 `command` | STDIO | **有状态** | 必须先 `connect()`，用完要 `close()`（否则子进程泄漏） |
| 有 `url` | HTTP | **无状态** | 每次调用临时建会话，不用管生命周期 |

- **有状态客户端必须在构造 `Toolkit` 之前 `connect()`** —— `Toolkit` 会检查，没连就抛 `ValueError`。
- 对话结束后必须 `close()` —— `close_runtime()` 负责（由 `chat` 模块在 finally 里调）。
- MCP 工具的命名空间是 `mcp__{客户端名}__{工具名}`，客户端名只允许 `[a-zA-Z0-9_-]`；
  AIQE 的 MCP 名称没有这个限制，所以这里会**规整**（非法字符换 `_`、重名加后缀）。

配置读不到 / 不是合法 JSON / 连不上 → 跳过并记进 `missing_mcps`，不影响其它能力。

## 5. 对外接口

```python
# 读智能体配置 + 校验项目归属（跨项目 → 404）
resolve_agent(db, agent_id, project_id) -> dict

# 装配运行时
await build_runtime(db, agent, workspace_path) -> AgentRuntime

# 释放资源（关掉 MCP 客户端）
await close_runtime(runtime) -> None
```

`AgentRuntime` 字段：

| 字段 | 说明 |
|------|------|
| `agent_id` / `name` | 智能体 id / 名称 |
| `system_prompt` | 系统提示词（智能体自己的；没填则用平台默认） |
| `model_id` / `model_config` | 绑定的模型 id / 配置（没绑 = 空串 / None） |
| `skills` | 已装配的 Skill 列表 |
| `mcp_clients` | 已装配的 MCP 客户端列表 |
| `missing_skills` / `missing_mcps` | 绑了但装不上的（被删了 / 配置坏了） |
| `agent_dir` | 智能体自己的目录（绝对路径）—— **对话归档位置**，不是文件工具的根目录 |

## 6. 没有工作空间时

Skill / MCP 都在**项目工作空间**下面，所以：

- 项目没配 `workspace_path`（或目录不存在）→ 装不了 Skill / MCP，
  只装配模型和提示词，并打一条 warning 日志。
- 同样地，`agent_dir` 也取不到（空串）→ 调用方**不归档**对话。

## 6.1 `agent_dir` 是什么

智能体自己的目录（`<项目工作空间>/.aiqe/agents/agent_<时间戳>/`），
**用来归档对话全文**（`conversation.md` / `messages.json`，见 `chat/record_store.py`）。

**它不是文件工具的根目录** —— 那个恒为项目工作空间（见 `chat` 模块 §3）。
智能体带的是**能力**（模型 / Skill / MCP / 提示词），不是工作目录。

目录由「智能体中心」在新建智能体时建好；被手工删掉了的话，
归档时会 `mkdir(parents=True, exist_ok=True)` 补建。

## 7. 安全约定

- 智能体按**项目隔离**：跨项目访问别人的智能体 id 一律按「不存在」处理（404）。
- 只读工作空间里 `.aiqe/skills/` 和 `.aiqe/mcp/` 下的文件，不写。
- 归档目录的路径由 `agent_center._paths.resolve_agent_dir` 校验，
  越出 `.aiqe/agents/` 一律拒绝。
- MCP 的 `env` / `headers` 来自用户自己在 MCP 中心配的内容；
  **不打 Key 到日志**（日志里只出现模型名 / 技能名 / MCP 名）。

## 8. 文件结构

```
app/modules/agent_runtime/
├── SPEC.md      # 本文件
├── service.py   # 装配运行时（模型 / 提示词 / 资源）
├── skills.py    # Skill 中心 → AgentScope 的 Skill
└── mcp.py       # MCP 中心 → AgentScope 的 MCPClient
```

## 9. 测试

`tests/test_chat_agent.py`，覆盖：

- 智能体绑定的模型优先于请求里的 `model_id` / 没绑时回退
- 智能体的系统提示词真的用上了
- 绑定的 Skill 装上了、没绑的没装、被删的跳过
- 绑定的 MCP 装上了、配置坏了跳过
- STDIO / HTTP 两种配置的客户端类型对
- MCP 名字规整（非法字符、重名）
- 智能体不存在 / 跨项目 → 404；绑定的模型被删 → 业务错误
