# mcp_center 模块规范（MCP 中心）

> 目标：让用户在页面上管理**当前项目工作空间**下的 MCP（Model Context Protocol）服务配置。
> 本期范围：**列表 / 新增 / 删除 / 查看 / 详情编辑（保存）/ 统计**。

## 1. 存储约定

MCP **配置正文不落数据库**，存在项目工作空间的文件系统里：

```
<project.workspace_path>/.aiqe/mcp/
  ├── example-server.json    # 每个 MCP 一个 JSON 配置文件（文件名 = MCP 名称）
  └── my-mcp.json
```

- `.aiqe` 是 AIQE 平台在项目工作空间下的约定目录。
- MCP 名称即文件名（去 `.json`）→ 后端严格校验（禁 `.` / `..` / 路径分隔符 / Windows 保留字符，长度 1-100）。
- 配置格式与 Claude Code 的 `mcp.json` 一致：

  ```json
  {
    "mcpServers": {
      "example-server": {
        "command": "npx",
        "args": ["-y", "mcp-server-example"]
      }
    }
  }
  ```

### 1.1 数据库里不存 MCP

MCP **不落数据库** —— 运行时读的是工作空间里的 `.json` 文件，文件是权威数据源。

需要记录「绑了哪些 MCP」时，写在**智能体中心**的 `agent_configs.mcp_clients` 字段里
（JSON 数组字符串，见 `agent_center/SPEC.md`）。

## 2. 接口契约

统一响应格式 `{ok, message, data}`，与前端 `api/http.js` 对齐。
所有接口都需要登录（`Authorization: Bearer <token>`）。
所有接口都按 `projectId` 定位工作空间 → **天然项目隔离**：切项目即看到那个项目的 MCP。

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/mcps?projectId=xxx` | 列表 |
| GET | `/api/mcps/stats?projectId=xxx` | 统计（总数 + 按类型分布） |
| GET | `/api/mcps/{name}?projectId=xxx` | 详情（完整配置，弹窗回显用） |
| POST | `/api/mcps?projectId=xxx` | 新增（新建 `<name>.json`） |
| PUT | `/api/mcps/{name}?projectId=xxx` | 保存（写回 `<name>.json`；改名时配置文件跟着改名） |
| DELETE | `/api/mcps/{name}?projectId=xxx` | 删除（删掉 `<name>.json`） |

> ⚠️ `/stats` 必须**声明在** `/{name}` **之前** —— FastAPI 按声明顺序匹配路由，
> 否则 `/mcps/stats` 会被当成「名叫 stats 的 MCP」。

### 列表返回的字段（驼峰，与前端一致）

```json
{
  "name": "example-server",
  "type": "command",
  "description": "示例 MCP 服务",
  "updatedAt": 1788852039363,
  "path": ".aiqe/mcp/example-server.json",
  "fileName": "example-server.json"
}
```

详情额外多三个字段：

```json
{
  "command": "npx -y mcp-server-example",   // 命令类型的 command+args 拼回一串；http 类型是 url
  "params": { "ROOT": "D:/tmp" },            // 命令类型是 env；http 类型是 headers
  "content": "{\n  \"mcpServers\": { … }\n}\n"   // 格式化后的 JSON 全文
}
```

统计返回：

```json
{ "total": 3, "command": 2, "http": 1, "unknown": 0 }
```

## 3. 列表项字段怎么来的

| 字段 | 来源 |
|------|------|
| `name` | 文件名去 `.json` |
| `type` | 服务配置里有 `command` → `command`；有 `url` → `http`；都没有 → `unknown` |
| `description` | 服务配置里的 `description`；取不到则用根节点的 `description`；都没有 → 空串 |
| `updatedAt` | 文件 mtime（毫秒） |
| `path` / `fileName` | 相对路径 / 文件名 |

- **服务配置**的取法：配置里有 `mcpServers` → 取它的第一个条目；
  没有但根节点自带 `command` / `url` → 根节点本身就是一个服务（扁平写法）。
- 说明上限 200 字符，超出截断。
- **坏文件不拖垮整个列表**：JSON 解析失败 / 结构异常的文件，类型显示 `unknown`、说明为空，仍然出现在列表里（用户能在页面上看到它的存在并删掉它）。

## 4. 新增规则

两种录入方式（请求体的 `mode`）：

### 4.1 `mode = "form"`（表单）

| 表单字段 | 落到配置里的位置 |
|----------|------------------|
| 名称 | 文件名 `<name>.json` + `mcpServers` 的 key |
| 类型 `command` | 启动命令 → `command` |
| 类型 `http` | 地址 → `url` |
| 环境变量 / 参数（键值对） | `command` 类型 → `env`；`http` 类型 → `headers` |
| 说明 | `description` |

- **启动命令按空白切成 `command` + `args`**：
  `npx -y mcp-server-example` → `{"command": "npx", "args": ["-y", "mcp-server-example"]}`。
- 键值对为空 → 不写 `env` / `headers` 字段。
- 说明为空 → 不写 `description` 字段。

### 4.2 `mode = "json"`（JSON 文本）

- 用户直接填完整 JSON，校验通过后落盘。
- 校验规则：
  - 必须是合法 JSON，且**根节点是对象**；
  - 要么有 `mcpServers`（非空对象，且**只能有一个服务**），要么根节点自带 `command` / `url`（扁平写法，会被自动包一层）；
  - 否则报错。
- **服务名统一改成 `name`**（文件名即身份）—— 用户在 JSON 里写的 key 会被替换。

### 4.3 通用

- 名称必填；输入带了 `.json` 后缀会自动去掉。
- 同名文件已存在 → `Conflict`（409）。
- 写文件用 `write_bytes`（不经过 `write_text`），避免 Windows 上 `\n` 被转成 `\r\n`。
- 落盘内容 = `json.dumps(indent=2, ensure_ascii=False)` + 换行。

## 5. 保存（编辑）规则

`PUT /api/mcps/{name}`，请求体：`{name, type, command, params, description}`。

- **改名**：`name` 与路径里的原名不同 → 视为改名。
  - 先写新文件 `<新名>.json`（服务名也改成新名），**再删旧文件**；
    中途失败不会丢配置。
  - 新名已被占用 → `Conflict`（409），原文件不动。
- **托管字段**按新值覆盖：`command` / `args` / `env`（command 类型）、
  `url` / `headers`（http 类型）、`description`。
  - **服务配置里其它字段原样保留**（如 `timeout` / `disabled` 等自定义字段）。
  - **类型切换时**，另一种类型的托管字段会被清掉（command → http 会清掉
    `command` / `args` / `env`）。
  - 参数清空 → 对应的 `env` / `headers` 字段被删除；说明清空 → `description` 被删除。
- **命令没改 → 原样保留原来的 `command` / `args`**：
  args 里的参数可能自带空格（`["--path", "C:/Program Files/x"]`），
  按空白重新切分会把它切坏，所以命令字符串没变时直接沿用原值。
- 配置文件不是合法 JSON → 拒绝保存（提示用户），**不会写坏文件**。
- 保存成功后文件 mtime 变了 → 列表里的「更新时间」随之更新。

## 6. 删除规则

- 删掉对应的 `.json` 配置文件。
- 文件不存在 → `NotFound`（404）。
- 名称非法 → `BizException`。

## 7. 错误处理

全部抛 `BizException` 子类，由 `middleware/error_handler.py` 转成 `{ok:false, message}`：

| 场景 | 异常 | 提示文案 |
|------|------|----------|
| MCP 不存在 | `NotFound` | MCP「X」不存在 |
| 名称重复 | `Conflict` | MCP「X」已存在 |
| 名称不合法 | `BizException` | MCP 名称不合法：… |
| 名称为空 | `BizException` | 请输入 MCP 名称 |
| 类型不支持 | `BizException` | 不支持的 MCP 类型：… |
| 缺启动命令 / 地址 | `BizException` | 请填写启动命令 / 请填写 MCP 地址 |
| JSON 格式错误 | `BizException` | JSON 格式错误：… |
| JSON 结构不对 | `BizException` | JSON 里的 mcpServers 必须是非空对象 / … |
| 编辑时文件是坏 JSON | `BizException` | MCP「X」的配置文件不是合法 JSON，无法编辑 |
| 项目没配工作空间 | `NotFound` | 项目未配置工作空间路径 |

## 8. 与前端的对接

前端 `api/mcp.js` 封装了这 6 个接口（**禁止直接 fetch**），
列表页在 `/mcp`，新增 / 编辑 / 查看**都走同一个弹窗**
（`GET /api/mcps/{name}` 用来给弹窗回显，不再有 `/mcp/:name` 详情页）。
后端不做鉴权分级 —— MCP 配置属于工作空间内的开发者配置，
登录即可读写（与 Skill 中心保持一致）。
