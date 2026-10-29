# agent_sessions 模块规范（智能体会话管理）

> 目标：给 AIQE 的对话加一层「会话」概念 —— **先定会话上下文（选不选智能体），再发起对话**；
> 工作目录恒为项目工作空间，对话记录按智能体分目录归档；历史会话可以列出来、可以恢复。
> 配套：前端 `aiqe/web/src/modules/agent-session/SPEC.md`；对话本身见 `app/modules/chat/SPEC.md`。

## 1. 为什么需要这张表

对话上下文（AgentScope 的 `AgentState`）存在 `chat_sessions` 里，只有一串 id，
看不出「这次对话属于哪个智能体、在哪个目录跑的、是什么类型的会话」。
`agent_sessions` 补上这层上下文，并给前端一份可查询的历史列表。

## 2. 表结构

表 `agent_sessions`（建表 SQL 在 `backend/init_db.sql`，应用启动时由
`app/db/ensure_schema.py` 幂等补建 —— **不会动已有数据**）：

```sql
agent_sessions (
  id              VARCHAR(32)   PRIMARY KEY,   -- 会话记录 id
  user_id         VARCHAR(32)   NOT NULL,      -- 归属用户（会话按用户隔离）
  project_id      VARCHAR(32)   NOT NULL,      -- 所属项目
  agent_id        VARCHAR(32)   NOT NULL,      -- 关联智能体（空串 = 默认对话）
  session_type    VARCHAR(50)   NOT NULL,      -- 会话类型（如 WEB界面分析）
  title           VARCHAR(200)  NOT NULL,      -- 标题（默认「新会话」）
  acp_session_id  VARCHAR(64)   NOT NULL,      -- AgentScope 会话 id（= chat_sessions.id）
  cwd             VARCHAR(500)  NOT NULL,      -- 工作目录（恒为项目工作空间）
  status          VARCHAR(20)   NOT NULL,      -- running / stopped
  stop_reason     VARCHAR(200)  NOT NULL,      -- 停止原因
  cancelled_at    BIGINT        NULL,          -- 停止时间
  created_at      BIGINT        NOT NULL,
  updated_at      BIGINT        NOT NULL
)
```

索引：`user_id` / `project_id` / `agent_id` + `created_at`（历史列表按时间倒序 + 按维度过滤）。

### `acp_session_id` 与 `id` 的区别

| id | 用途 |
|----|------|
| `id` | 会话**记录**的 id —— 历史列表里点「停止 / 删除」用它 |
| `acp_session_id` | **对话上下文**的 id —— 发消息时当 `session_id` 带上它就能接上上下文 |

两个都是 32 位 hex（`uuid4().hex`），创建时各生成一个。

### `cwd` 怎么定

**恒为项目工作空间** —— 选了智能体也一样（智能体带的是能力，不是工作目录）。

### 归档目录（`recordDir`，计算值，不入库）

对话全文落盘的位置（见 `chat/record_store.py`）：

| 情况 | recordDir |
|------|-----------|
| 选了智能体 | `<项目工作空间>/.aiqe/agents/agent_<时间戳>/`（智能体自己的目录） |
| 没选（默认对话） | 空串（不归档） |

**不入库**：响应时按 `agent_id` 现算（`agent_configs.workspace_path` 相对路径 →
绝对路径），所以表结构不用改，历史数据也不用迁移。

智能体目录被手工删掉了 → 创建会话时**补建**（对话记录要往里写）。
路径不合法（越出 `.aiqe/agents/`）→ 拒绝，回退到空串并打 warning。

## 3. 接口契约

统一响应格式 `{ok, message, data}`（`app/common/response.py`），都要登录。
**会话按用户隔离**：别人的会话 id 一律按「不存在」处理（404）。

### POST /api/agent-sessions —— 新建会话

Query：`projectId`（必填）
Body：

```json
{ "agentId": "ag261026222419397", "sessionType": "WEB界面分析", "title": "新会话" }
```

- `agentId` 留空 = 默认对话（不归档，`recordDir` 为空串）
- `sessionType` 留空 = `默认对话`
- `title` 留空 = `新会话`
- 智能体不存在 / 不属于该项目 → 404

响应 `data`：

```json
{
  "id": "6f1c...", "userId": "u001", "projectId": "p261...",
  "agentId": "ag261...", "agentName": "接口智能体",
  "sessionType": "WEB界面分析", "title": "新会话",
  "acpSessionId": "be38...",
  "cwd": "D:/.../APP项目-拉拉货",
  "recordDir": "D:/.../APP项目-拉拉货/.aiqe/agents/agent_20261026222419",
  "status": "running", "stopReason": "", "cancelledAt": null,
  "createdAt": 1793024659397, "updatedAt": 1793024659397
}
```

### GET /api/agent-sessions —— 列表

Query：`projectId` / `agentId` / `status` / `limit`（默认 50，最大 200），均可留空 = 不过滤。
按 `created_at` 倒序。返回 `AgentSessionOut` 数组。

### GET /api/agent-sessions/{id} —— 详情

### GET /api/agent-sessions/{id}/messages —— 会话里的消息

从 AgentScope 的对话上下文（`chat_sessions.state_json`）还原，
返回 `[{role, name, content}]`。`role` 是 `user` / `assistant` / `system`。
用途：历史列表里点开一个会话时，把之前聊的内容显示出来。

### POST /api/agent-sessions/{id}/stop —— 停止 / 取消

Body：`{"reason": "用户停止"}`。状态 → `stopped`，记 `stop_reason` + `cancelled_at`。
**对话上下文保留**（历史里还能看到之前聊了什么）。已经停过的会话再停一次 → 直接返回原记录。

### DELETE /api/agent-sessions/{id} —— 删除

删记录 + 删它的对话上下文（不留孤儿数据）。
**不删归档文件** —— 智能体目录下的 `conversation.md` / `messages.json` 是持久记录，
需要清理的话由用户自己删目录。

## 4. 与其它模块的关系

```
agent_sessions → agent_center   取智能体配置 / 解析智能体归档目录
agent_sessions → project        取项目工作空间目录
agent_sessions → chat           只读对话上下文（会话消息）+ 删上下文
chat           → agent_runtime 装配智能体（模型 / Skill / MCP / 提示词）
```

**chat 不依赖本模块**：对话时的归档目录由 `agent_id` 推导（智能体 → 它的目录），
不需要回头查会话记录，所以没有循环依赖。

## 5. 工作目录 / 归档目录怎么落地

| 环节 | 做法 |
|------|------|
| 建会话 | `cwd` = **项目工作空间**（恒定）；`recordDir` = 智能体自己的目录（选了智能体才有） |
| 跑对话 | `chat.service.prepare_run` 的文件工具根目录 = **项目工作空间**（选了智能体也不换） |
| 产出数据 | 模型的 Read / Write / Edit / Glob 被 `ProjectBackend` 限制在**项目工作空间**内 |
| 归档 | `chat.record_store` 把对话全文写进智能体自己的目录（`conversation.md` / `messages.json`） |

→ 不同智能体的对话记录分别落在各自的 `.aiqe/agents/agent_<时间戳>/` 下，
但它们**读写文件时看到的始终是同一个项目目录**。

Skill / MCP 仍然从**项目工作空间**加载（`.aiqe/skills/`、`.aiqe/mcp/`）——
它们是项目级资源。

## 6. 日志

```
[agent_sessions] 新建会话: id=6f1c... agent=ag261... type=WEB界面分析 cwd=D:/.../APP项目-拉拉货
[agent_sessions] 停止会话: id=6f1c... reason=用户停止
```

## 7. 文件结构

```
app/modules/agent_sessions/
├── SPEC.md          # 本文件
├── router.py        # /api/agent-sessions/*
├── schemas.py       # AgentSessionCreate / AgentSessionOut / AgentSessionStop / AgentSessionMessageOut
└── service.py       # 建 / 列 / 查 / 停 / 删 + 读会话消息 + 算归档目录
```

## 8. 测试

`tests/test_agent_sessions.py`：
- 建会话（默认对话 / 带智能体）→ cwd、recordDir、agent_id、status、acp_session_id 对不对
- 智能体跨项目 → 404；智能体不存在 → 404
- 列表过滤（项目 / 智能体 / 状态）
- 详情 / 停止 / 删除
- 会话消息能还原出来
- 别的用户的会话读不到（404）
- **工作目录恒定**：选了智能体 → 文件工具根目录仍是项目目录，归档目录才是它的目录

## 9. 本期不做

- ❌ 会话改名
- ❌ 会话按标签 / 关键字搜索
- ❌ 归档文件的在线查看 / 下载接口（文件已经在磁盘上）
- ❌ 跨项目共享会话
