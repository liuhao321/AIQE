# agent_memory 模块规范（智能体跨会话长期记忆）

> 目标：让同一个智能体**跨会话**记住「以后还会用到的信息」。
> 方案：AgentScope 官方的 `AgenticMemoryMiddleware` + 本地 Markdown 文件。

## 1. 为什么单独一个模块

「智能体中心」存配置、「agent_runtime」装配零件、「chat」跑对话，
长期记忆是**第四件事**：它有自己的目录约定、自己的工具放行、自己的提示词约定，
塞进任何一个已有模块都会把那个模块撑变形。

```
agent_center ──配置──▶ agent_runtime ──零件──▶ chat
                                              │
                                              ▼
                                        agent_memory
                                    （目录 / 中间件 / 提示词约定）
```

依赖方向**单向、无环**：

```
agent_memory ← chat          （chat 调 agent_memory，不反过来）
agent_memory ← agent_runtime （不依赖任何一个）
```

> 本模块**没有 router**，所以不在 `app/modules/registry.py` 里注册
> （注册表聚合的是各模块的 HTTP 路由，本模块不对外提供接口）。
> 与 `agent_runtime` 同理。

## 2. 记忆放在哪

```
<项目工作空间>/.aiqe/agents/agent_<时间戳>/Memory/
├── MEMORY.md     # 索引：每次对话都进系统提示词
├── user_x.md     # 一条记忆一个文件
└── project_y.md
```

- 目录里的 `agent_<时间戳>` 是**建智能体时定死**的
  （写进 `agent_configs.workspace_path`，见 `agent_center/_paths.py`），
  **不会**每次会话重新生成 —— 这是「跨会话」能成立的根本原因。
- 不同智能体 → 不同 `agent_<时间戳>` → 记忆**天然隔离**，互不串。
- 记忆目录**恒在项目工作空间内**，所以文件工具（Read / Write / Edit）够得到。

## 3. 三个角色

照搬 AgentScope 官方方案（`agentscope/examples/long_term_memory/agentic_memory/main.py`）：

| 角色 | 干什么 | 代码位置 |
|------|--------|----------|
| `AgenticMemoryMiddleware` | ① 把 MEMORY.md 索引注入系统提示词；② 每轮对话**异步**用 LLM 挑出相关记忆文件，作为 Hint 塞进上下文 | `agent_memory.service.build_middleware` |
| Read / Write / Edit | **由智能体自己**写记忆文件、写索引行 | `chat/workspace.py:build_toolkit` |
| 权限白名单 | 记忆目录进 `working_directories` → Write/Edit 自动放行 | `agent_memory.service.grant_write_permission` |

中间件用**默认的 `LocalBackend`**：纯本地文件，
**不引向量数据库、不起额外服务**（验收标准要求）。

## 4. 提示词约定

中间件自带的说明（AgentScope 的 "Auto Memory" 章节）也会进系统提示词，
AIQE 在**系统提示词末尾**再追加一段中文约定，把格式写死，
免得同一个智能体每次写出来的记忆长得不一样：

- 每个记忆文件顶部必须有 YAML frontmatter：`name` / `description` / `type`
  （`type` 只能是 `user` / `feedback` / `project` / `reference`）
- `feedback` / `project` 的正文固定三段式：规则或事实 → `Why:` → `How to apply:`
- 每建一个记忆文件，同步在 MEMORY.md 加一行索引：`- [名字](文件名.md) — 一句话说明`
- 只写「以后真的还会用到」的信息，临时话题不写（避免目录膨胀）

## 5. 权限

记忆目录进 `permission_context.working_directories` 后，
Write / Edit 在 `ACCEPT_EDITS` 模式下自动放行。

平台对话是**无人值守**的，权限模式用的是 `DONT_ASK`
（AgentScope 文档里它是 `ACCEPT_EDITS` 的无人值守版：
「工作区内的写自动放行，其余一律 DENY 并把拒绝原因回喂给模型」）。

**为什么不直接用 `ACCEPT_EDITS`**：`ACCEPT_EDITS` 对工作目录外的操作返回 `ASK`，
Web 聊天里没人能确认 → 回复会停在「等待人工确认」，
还会把这份停住的状态存进库，下一轮直接抛
`Agent is waiting for N tool calls ... but received no event`，整个会话报废。
`DONT_ASK` 在「工作目录内的写」上与 `ACCEPT_EDITS` **行为完全一致**（都自动放行），
差别只在工作目录外是「拒绝」还是「卡住等人」—— 对无人值守场景，拒绝对。

## 6. 对外接口

```python
memory_dir_of(agent_dir) -> str                    # <智能体工作目录>/Memory
ensure_layout(agent_dir) -> str                   # 建目录 + 空 MEMORY.md（幂等）
build_middleware(agent_dir) -> AgenticMemoryMiddleware | None
grant_write_permission(state, mem_dir) -> None    # 记忆目录进可写白名单
instructions(mem_dir) -> str                      # 「长期记忆使用约定」提示词段
bind(agent_dir, state) -> MemoryBinding           # 一站式装配（chat 模块用这个）
```

`MemoryBinding` 字段：

| 字段 | 说明 |
|------|------|
| `memory_dir` | 记忆目录绝对路径（没装配 = 空串） |
| `middleware` | 挂到 Agent `middlewares` 的中间件（没装配 = None） |
| `instructions` | 追加到系统提示词末尾的约定（没装配 = 空串） |

## 7. 安全约定

- 记忆目录由 `agent_center._paths.resolve_agent_dir` 校验过的
  `agent_dir` 推导，**不会**越出 `.aiqe/agents/`。
- 记忆文件只能落在记忆目录里 —— 文件工具的 backend 把该目录**显式**列为
  允许的根目录之一（`chat/workspace.py:ProjectBackend`）。
- 只读别的智能体的记忆目录 = 越界 → 被 backend 拒绝。
- 记忆内容不进日志（可能含用户隐私）。

## 8. 文件结构

```
app/modules/agent_memory/
├── SPEC.md      # 本文件
└── service.py   # 目录 / 中间件 / 白名单 / 提示词约定
```

## 9. 验证

`scripts/verify_agent_memory.py`（不碰共享 MySQL、不起额外服务）：

1. 用生产代码装配一个 Agent（同一套 `bind` + toolkit）
2. 第一轮：让 Agent 记住「用户住在长沙，喜欢简洁的中文回答」→ 检查 Memory/ 下落了文件
3. **销毁 Agent 实例**，用**同一个 Memory 目录**重新 new 一个 Agent
4. 第二轮：问「你还记得我住哪、喜欢什么回答风格吗」→ 检查能从文件里读回来

`tests/test_agent_memory.py` 覆盖纯函数部分（目录推导 / 幂等建目录 / 白名单 / 提示词）。
