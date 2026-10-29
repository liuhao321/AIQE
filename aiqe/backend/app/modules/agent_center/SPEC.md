# agent_center 模块规范（智能体中心）

> 目标：让用户在页面上管理**当前项目**下的智能体（Agent）配置。
> 范围：**列表 / 新增 / 编辑 / 删除 + 绑定模型 / Skill / MCP**。

## 1. 存储约定

配置**存数据库**，工作空间**存文件系统**，两者一一对应。

### 1.1 数据库表 `agent_configs`

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | VARCHAR(32) | 主键，`ag` + 时间戳 |
| `name` | VARCHAR(100) | 智能体名称（必填；同一项目内唯一） |
| `description` | VARCHAR(500) | 说明（选填，默认空串） |
| `system_prompt` | LONGTEXT | 系统提示词（选填，多行） |
| `model_id` | VARCHAR(100) | **绑定的模型 id**（模型中心 `models.id`；空串 = 不绑定） |
| `skills` | LONGTEXT | **绑定的 Skill 名称列表**（JSON 数组字符串） |
| `mcp_clients` | LONGTEXT | **绑定的 MCP 名称列表**（JSON 数组字符串） |
| `workspace_path` | VARCHAR(500) | 工作空间路径（**相对项目工作空间**） |
| `project_id` | VARCHAR(32) | 所属项目 |
| `migration_pending` | TINYINT(1) | 是否待迁移到新的执行引擎（0 = 不需要） |
| `enabled` | TINYINT(1) | 是否启用（默认 1） |
| `engine_code` | VARCHAR(50) | 目标执行引擎代码（默认 `AgentScope`） |
| `created_at` / `updated_at` | BIGINT | 创建 / 更新时间（毫秒时间戳） |

- 唯一键：`uk_agent_configs_name (project_id, name)` —— 名称只在项目内唯一。
- 建表 SQL 在 `init_db.sql`（模块不自己建表）；
  已存在的旧表由 `app/db/ensure_schema.py` 在启动时**补列 / 改列名**（保留数据）：
  `model` → `model_id`、`mcp` → `mcp_clients`，并补 `migration_pending` / `engine_code`。

#### 「选择 skills / mcp 后回写」的数据格式

在弹窗里勾选 Skill / MCP 并保存后，落库的行长这样：

```sql
INSERT INTO `agent_configs`
  (`id`, `name`, `description`, `skills`, `mcp_clients`, `workspace_path`,
   `model_id`, `project_id`, `migration_pending`, `enabled`,
   `created_at`, `updated_at`, `engine_code`)
VALUES
  ('ag261026222419397', 'PC 测试智能体', '负责PC功能自动化智能体',
   '["huace-pc-testpoint", "huace-pc-case-generator", "huace-pc-record", "huace-pc-automation"]',
   '[]',
   '.aiqe/agents/agent_20261026222419',
   '', 'p261010223049775', 0, 1,
   1793024659397, 1793025685724, 'AgentScope');
```

要点：

- `skills` / `mcp_clients` 存的是**名称列表的 JSON 数组字符串**（不是对象、不是路径）。
- `model_id` 存**模型 id**；没选模型 = 空串。
- `migration_pending` 固定 0；`engine_code` 写当前运行时（`AgentScope`）。
- `created_at` / `updated_at` 用**毫秒时间戳**（与平台其它表一致）。

### 1.2 智能体自己的目录

```
<project.workspace_path>/.aiqe/agents/
  ├── agent_20261026214530/      # 每个智能体一个独立目录
  └── agent_20261026214531/
```

- 目录名 = `agent_` + 时间戳（`%Y%m%d%H%M%S`），同一秒内重复则加 `-2` / `-3` 后缀。
- **目录名与智能体名称解耦** → 改名只改 DB 的 `name`，目录不动。
- `workspace_path` 存相对路径，统一用 `/` 分隔：`.aiqe/agents/agent_20261026214530`。
- 这个目录用来**归档对话全文**（`conversation.md` / `messages.json`），
  **不是**文件工具的根目录（那个恒为项目工作空间，见 `chat` 模块 §3）。

## 2. 接口契约

统一响应格式 `{ok, message, data}`，与前端 `api/http.js` 对齐。
所有接口都需要登录（`Authorization: Bearer <token>`）。
所有接口都带 `projectId` → **天然项目隔离**：切项目即看到那个项目的智能体。

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/agents?projectId=xxx` | 列表 |
| GET | `/api/agents/{id}?projectId=xxx` | 详情 |
| POST | `/api/agents?projectId=xxx` | 新增（建目录 + 插记录） |
| PUT | `/api/agents/{id}?projectId=xxx` | 编辑（基础字段 + 绑定项） |
| DELETE | `/api/agents/{id}?projectId=xxx` | 删除（删目录 + 删记录） |

- 智能体用 **`id` 标识**（不是 name）：改名时 URL 不会失效。
- 跨项目访问别人的 id → 一律按「不存在」（404）处理。

### 输出字段（驼峰，与平台其它模块一致）

```json
{
  "id": "ag261026214530123",
  "name": "接口智能体",
  "description": "跑接口测试",
  "systemPrompt": "你是一个测试助手。",
  "model": "m25010112000001",
  "modelName": "GPT-4o",
  "skills": ["skill-a", "skill-b"],
  "mcp": ["mcp-a"],
  "workspacePath": ".aiqe/agents/agent_20261026214530",
  "projectId": "pj001",
  "enabled": true,
  "engineCode": "AgentScope",
  "migrationPending": false,
  "createdAt": 1788852039363,
  "updatedAt": 1788852039363
}
```

- `model` 存**模型 id**（DB 列 `model_id`），`modelName` 是解析出来的**模型名称**（列表页展示用）。
- `mcp` 是绑定的 MCP 名称数组（DB 列 `mcp_clients`）。
- 模型被删了 → `modelName` 为空串（列表照常显示，不报错）。

## 3. 新增规则

请求体：`{name, description, system_prompt, model, skills, mcp}`。

1. 名称必填（去首尾空白）；同一项目内重名 → `Conflict`（409）。
2. 绑定项校验：非空的 `model` 必须在模型中心存在，否则 → `BizException`。
3. 建目录 `<workspace>/.aiqe/agents/agent_<时间戳>/`。
4. 插一条记录（绑定项没传就是空）。
5. **入库失败 → 把刚建的目录删掉**，不留垃圾目录。

## 4. 编辑规则

`PUT /api/agents/{id}`，请求体：`{name, description, system_prompt, model, skills, mcp}`。

- 字段传 `None` = 不改；传空串 / 空列表 = 清空（解绑）。
- 改名 → 查重后改 `name`（**工作空间目录不动**）。
- 绑定项一起写回：
  - `model` → 存模型 id 到 `model_id`（校验模型存在）。
  - `skills` / `mcp` → 存名称列表 JSON 到 `skills` / `mcp_clients`；
    **去空白 / 剔空 / 去重 / 限长**（单项 ≤200 字符，≤200 个）。
- `enabled` / `workspace_path` / `engine_code` / `migration_pending` 一律不动。
- `updated_at` 刷新 → 列表里的「更新时间」随之更新。

## 5. 绑定项的数据来源

| 绑定项 | 来源 | 说明 |
|--------|------|------|
| 模型 | 模型中心 `models` 表（**全局**，不按项目隔离） | 跨模块**只读**，用 `model_center.service.list_models` |
| Skill | 当前项目 `.aiqe/skills/<name>/` | 目录名 = Skill 名称 |
| MCP | 当前项目 `.aiqe/mcp/<name>.json` | 文件名（去后缀）= MCP 名称 |

- 绑定的是**名称**（Skill / MCP）和 **id**（模型）—— 名称在项目内稳定，可读性好。
- 绑定的 Skill / MCP 被从中心删掉后，智能体里的记录**保留**（不清空），
  前端回显时标成「已失效」。

## 6. 删除规则

1. 先删工作空间目录 `<workspace>/<workspace_path>/`。
   - 目录删不掉（文件被占用等）→ 整体失败，记录仍在，用户可重试（状态一致）。
2. 再删数据库记录。

## 7. 错误处理

全部抛 `BizException` 子类，由 `middleware/error_handler.py` 转成 `{ok:false, message}`：

| 场景 | 异常 | 提示文案 |
|------|------|----------|
| 智能体不存在 / 跨项目访问 | `NotFound` | 智能体不存在 |
| 名称重复 | `Conflict` | 智能体「X」已存在 |
| 名称为空 | `BizException` | 请输入智能体名称 |
| 名称超长 | `BizException` | 智能体名称不能超过 100 个字符 |
| 绑定的模型不存在 | `BizException` | 绑定的模型不存在，请重新选择 |
| 项目不存在 | `NotFound` | 项目不存在 |
| 项目没配工作空间 | `NotFound` | 项目未配置工作空间路径 |
| 路径越界 | `BizException` | 智能体工作空间路径不合法 |

## 8. 安全约定

- 只读写 `.aiqe/agents/` 目录下的内容：
  `resolve_agent_dir()` 解析绝对路径后校验必须落在该目录内，否则拒绝。
- 读接口**不会**顺手在磁盘上建目录。
- 后端不做鉴权分级 —— 智能体配置属于开发者配置，登录即可读写
  （与 Skill 中心 / MCP 中心保持一致）。

## 9. 与前端的对接

前端 `api/agent.js` 封装了这 5 个接口（**禁止直接 fetch**），
列表页在 `/agent`，新增 / 编辑走同一个弹窗（弹窗分「基本信息」「绑定资源」两个 TAB）。

## 10. 后续

- `enabled` 的开关入口（本期字段存在，但没有 UI 开关）。
- 绑定项被删后自动解绑（本期保留记录，前端标「已失效」）。
