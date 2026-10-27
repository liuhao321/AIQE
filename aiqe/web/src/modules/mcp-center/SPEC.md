# mcp-center 前端模块规范（MCP 中心）

> 目标：在 `/mcp` 页面管理**当前项目**工作空间 `.aiqe/mcp` 下的 MCP 服务配置。
> 本期范围：**列表 / 新增（表单 + JSON）/ 编辑（弹窗回显）/ 查看（弹窗只读）/ 删除 / 统计**。

## 1. 路由与入口

| 项 | 值 |
|----|----|
| 列表路由 | `/mcp`（name = `McpCenter`） |
| 详情路由 | **无** —— 新增 / 编辑 / 查看**全部走弹窗**，不跳独立页面 |
| 兼容跳转 | `/mcp/:name` → `redirect: '/mcp'`（旧链接自动回列表） |
| 菜单 | **无侧栏菜单入口**（加入 `HIDDEN_MENU_MODULES`） |
| 入口 | 顶栏 header 的「MCP 中心」按钮（`MainLayout.vue`），图标 `Connection` |

> MCP 名称（= 文件名去 `.json`）只在弹窗内部使用，不再作为路由参数。

## 2. 列表页结构

```
.page-container
├── <WorkspaceHeader>        标题 + 说明（左侧） + 存储路径（右上角 .path-box）
├── [未选项目] el-empty      引导到「项目列表」
└── [已选项目]
    └── .glass-card.mcp-card
        ├── .toolbar         刷新 | 共 N 个 MCP（绿徽章）+ 类型分布小字 | 新增 MCP
        └── el-table         MCP 名称 / 类型 / 说明 / 更新时间 / 操作（右对齐）
```

> 顶部不再单独放 `.stat-card` 大数字卡：数量收进工具栏的绿色徽章，
> 类型分布收进徽章右侧小字，存储路径收进头部卡右上角 —— 与参考稿的克制排版一致。
>
> 页头用共享组件 `components/WorkspaceHeader.vue`，与 Skill 中心页头**完全同款**
> （同一个组件，不各写一份 CSS）。`WorkspaceHeader` 的 props：
> `title` / `desc`（纯文本）/ `path`（右上角路径框）；说明里要放行内代码时用
> `#desc` 插槽（插槽内容属于父组件作用域，组件内样式要用 `:deep(code)` 才能命中）。

操作列三个按钮：**查看**、**编辑**、**删除**（`size="small"` 实心按钮，
删除为 `type="danger"`）—— 与 Skill 中心卡片里的操作按钮**保持同一套样式**。

- 「查看」→ 打开弹窗（**只读**模式），不回显为可编辑页面。
- 「编辑」→ 打开弹窗（**编辑**模式），字段回显原值。
- 「删除」→ `ElMessageBox.confirm` 二次确认 → 删掉 JSON 配置文件。
- 类型列用 `el-tag` 徽章（浅色底 + 同色文字，非实心渐变）：命令 / HTTP / 未知。
- 说明为空显示「—」（灰色）。
- 更新时间取文件 mtime，格式 `YYYY-MM-DD HH:mm:ss`（列宽固定 + `nowrap`，别折成两行）。
- 操作列**不使用 `fixed="right"`**：本表列宽固定放得下，固定列会在卡片上留一道
  竖直色差（全局 fixed 列强制实底），反而脏。

## 3. 弹窗（新增 / 编辑 / 查看 共用）

弹窗组件：`components/McpFormDialog.vue`（列表页 `McpCenter.vue` 引用）。

| 模式 | `mode` prop | 入口 | 表单字段 | 底部按钮 |
|------|-------------|------|---------|---------|
| 新增 | `create` | 工具栏「新增 MCP」 | 空 | 取消 / **创建** |
| 编辑 | `edit` | 行内「编辑」 | 回显原值 | 取消 / **保存** |
| 查看 | `view` | 行内「查看」 | 回显原值（**只读**） | 关闭 / **编辑** |

- **同一个弹窗组件**承担三种模式，列表页只负责传 `mode` / `mcp` / `projectId`。
- **弹窗排版**（对齐参考稿）：`width=680px` + `align-center` + 自定义 `#header`
  （标题 + 副标题 + 自绘关闭按钮，因此必须 `:show-close="false"` 关掉 EP 自带的 X）。
- **表单采用「标签在上」的堆叠布局**：`el-form label-position="top"`，
  每个字段下方跟一行 `.form-tip` 辅助说明（`.form-tip` 必须 `width: 100%`，
  否则会被 el-form-item 的 flex 布局挤到输入框同一行右侧）。
- **回显**：编辑 / 查看打开时调 `GET /mcps/{name}` 拉详情，填：
  - `name` / `type` / `command`（命令类型的 `command`+`args` 拼回一串）/ `params`（`env` 或 `headers`）/ `description`
  - 键值对行：`Object.entries(params)` → 每行 `{ key, value }`
  - 原始 JSON：`content` → 弹窗底部「JSON 原文」可折叠块（默认收起）
- **录入方式（表单 / JSON）分段控件只在新增模式出现**（后端 PUT 只接受表单字段，编辑走表单回显）。
- **只读模式**：所有输入框 `disabled`，弹窗底部不显示「保存」。
- **查看 → 编辑**：只读弹窗底部有「编辑」按钮 → 切到 `edit` 模式（数据已在手，不用重新拉）。
- **改名**：编辑模式下 MCP 名称可改（它就是文件名），保存时后端写新文件、删旧文件。
- **保存失败**：后端返回 `ok:false` → `ElMessage.error` 提示，弹窗状态不变。
- **读不到**（MCP 被删了 / 名称不存在）→ `ElMessage.error` 提示，弹窗里表单保持空白。
- **JSON 原文**：`pre` 块 + 折叠箭头（`.raw-content`），默认收起（查看模式默认展开）。

### 3.1 新增模式（表单 / JSON）

```
[录入方式] 分段控件：表单 | JSON + 右侧提示文字    ← 仅新增
[MCP 名称]  必填 → 配置文件名（后端自动补 .json）
── 表单模式 ──
[类型]      command / http
[启动命令 / 服务地址]
[环境变量 / 请求头]   键值对编辑器（可增删行）+ 虚线「添加一项」
[说明]
── JSON 模式 ──
[配置 JSON]  textarea，默认填入示例
```

- **默认展示 JSON 示例**（`api/mcp.js` 的 `MCP_JSON_EXAMPLE`）：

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

- 表单模式下，标签随类型联动（`command` → 启动命令 / 环境变量；
  `http` → 服务地址 / 请求头）。
- 键值对编辑器：每行「键 + 值 + 删除」，下面一个**虚线全宽**「添加一项」按钮（`.add-kv`）；
  提交时转成对象，**空键的行被忽略**。
- JSON 模式下名称留空时，失焦会自动从 JSON 的 `mcpServers` 唯一 key 里提取名称。
- 提交前本地校验（后端还会再校验一遍，后端为准）。

## 4. 数量统计

工具栏左边的绿色徽章显示**当前项目 MCP 总数量**（数据来自 `GET /mcps/stats`），
徽章右侧小字显示类型分布（`命令 N · HTTP N`，有未知类型时追加 `未知 N`）。

- **实时反映增删后的数量**：新增 / 编辑 / 删除成功后立刻重新拉列表 + 统计。
- 弹窗保存成功后由父组件监听 `@saved` 触发刷新。

## 5. 数据来源与项目隔离

- 当前项目来自 `stores/currentProject.js` 的 `useCurrentProjectStore()`。
- 所有请求都带 `projectId`（后端据此定位工作空间）→ **天然项目隔离**。
- 列表页有 `watch(projectId)`：切项目即重新拉数据。
- 未选项目时显示引导空态，不发请求。

## 6. API 封装

统一走 `api/mcp.js`（内部用 `api/http.js`，**禁止直接 fetch**）：

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/mcps?projectId=xxx` | 列表 |
| GET | `/mcps/stats?projectId=xxx` | 统计（总数 + 类型分布） |
| GET | `/mcps/{name}?projectId=xxx` | 详情（弹窗回显用） |
| POST | `/mcps?projectId=xxx` | 新增 |
| PUT | `/mcps/{name}?projectId=xxx` | 保存（body: `{name, type, command, params, description}`） |
| DELETE | `/mcps/{name}?projectId=xxx` | 删除 |

新增请求体：

```js
// 表单模式
{ name, mode: 'form', type: 'command' | 'http', command, env: {k: v}, description }
// JSON 模式
{ name, mode: 'json', content: '<JSON 文本>' }
```

> 新增用 `env`，保存（PUT）用 `params` —— 两个字段名不一样，别写混。

## 7. 状态管理注意（Vue 3）

- 表单对象用 `reactive({...})` → 模板里一律 `form.xxx`；**不得写 `form.value.xxx`**。
- 标量（列表 / 弹窗开关 / 录入方式 / JSON 文本）用 `ref(...)` → 脚本里 `.value`，模板里自动解包。
- 键值对行用 `ref([])`（数组内是普通对象，模板里 `v-model="row.key"` 直接改）。
- 模板里用到的每个函数都必须在 `<script setup>` 里定义（漏定义会在渲染时抛
  `_ctx.xxx is not a function`，导致整个页面渲染中断）。
- 弹窗组件的 `mode` prop 表示「新增 / 编辑 / 查看」，组件内部「录入方式」用
  `inputMode` 命名，避免同名混淆。

## 8. 样式注意（scoped CSS + 双主题）

### 8.1 共享页头组件 `components/WorkspaceHeader.vue`

全站「中心类」列表页共用同一个页头组件，**不要各写一份 CSS**：

| 用法 | 写法 |
|------|------|
| 标题 + 纯文本说明 | `<WorkspaceHeader title="X" desc="说明文字" />` |
| 标题 + 富文本说明（带行内代码） | `<WorkspaceHeader title="X"><template #desc>…</template></WorkspaceHeader>` |
| 右上角自定义内容 | `<template #extra>…</template>`（如「当前项目」标签） |
| 右上角工作空间路径 | `path="D:\\xxx\\.aiqe\\mcp"` → 渲染成 `.path-box` |

- 说明插槽里放行内 `<code>` 时，样式由组件内的 `.header-desc :deep(code)` 提供
  （插槽内容属于父组件作用域，父组件的 scoped 规则命中不了，必须用 `:deep`）。
- **不传 `path` 就不渲染右上角路径框** —— 需要「不显示项目地址」的页面不要传。

已在用的页面：MCP 中心、Skill 中心、项目中心、工作空间、AI-测试环境、AI-动态函数管理、
AI-自动化流程编排、AI-自动化测试计划、AI-自动化测试报告。

### 8.2 踩坑记录

- **弹窗被 Teleport 到 body**：`.el-dialog` 根节点**拿不到**本组件的 `data-v-xxx`
  scope id，所以组件内的普通 scoped 选择器（`.mcp-dialog .el-dialog__body`）**不会生效**，
  必须写成 `:global(.el-dialog.mcp-dialog .el-dialog__body)`。
- **`:global()` 与主题前缀不能混写**：`html[data-theme="light"] :global(...)` 会被
  Vue 的 scoped 编译器**丢掉前缀**（编译成无条件规则），浅色样式会泄漏到深色主题。
  正确写法是把整条选择器包进 `:global()`：
  `:global(html[data-theme="light"] .el-dialog.mcp-dialog .el-dialog__footer) { ... }`。
- **浅色主题下所有文字必须是黑色**（`index.css` 有全局强制黑字规则，只排除
  `.el-tag` / `.el-button` / `code` / `pre` / `.method-badge`）。
  → 自定义文字颜色一律用 `var(--color-text-3)` 等 token（浅色下自动变黑），
  **不要写死灰色**；需要彩色文字时改用 `el-tag` / `el-button`。
- **类型徽章用 `el-tag` 而不是自定义 `<span>`**：自定义 span 的颜色会被浅色主题
  的全局黑字规则压掉；`el-tag` 被排除在外，可以通过 `--el-tag-text-color` /
  `--el-tag-bg-color` / `--el-tag-border-color` 三个变量配深浅两套色。
