# agent-center 前端模块规范（智能体中心）

> 目标：在 `/agent` 页面管理**当前项目**下的智能体，并绑定模型 / Skill / MCP。
> 范围：**列表 / 新增 / 编辑 / 删除 + 绑定**。

## 1. 文件

```
modules/agent-center/
├── routes.js              # 路由：/agent → AgentCenter
├── SPEC.md                # 本文件
├── components/
│   └── AgentFormDialog.vue   # 新增 / 编辑弹窗（独立组件）
└── views/
    └── AgentCenter.vue    # 列表页（卡片网格）+ 挂载弹窗 + 删除

api/agent.js               # 接口封装（走 http.js，禁止直接 fetch）
```

- 注册：`src/modules/index.js` 里 `import agentCenterModule` + 加进 `modules` 数组。
- 该模块**不占侧栏菜单**（在 `HIDDEN_MENU_MODULES` 里），入口在顶栏（`MainLayout.vue` 的「智能体中心」）。
- 与「模型中心 / Skill 中心 / MCP 中心」保持一致。

## 2. 页面结构

```
WorkspaceHeader（标题 + .aiqe/agents 路径 + 说明）
  └── glass-card
      ├── toolbar：刷新 | 数量胶囊 ······ 新增智能体
      └── agent-body
          └── agent-grid（卡片网格）

<AgentFormDialog v-model="dialogVisible" :mode="dialogMode"
                 :project-id="projectId" :agent="activeRow" @saved="load" />
```

未选项目时显示「请先到「项目列表」选择一个当前项目」的引导空态。

## 3. 卡片内容

每张卡片按顺序展示：

| 区域 | 字段 | 空值显示 |
|------|------|----------|
| 卡片头 | `name` | —（必填，不会为空）；`enabled=false` 时带「已停用」标签 |
| 说明 | `description` | `（无说明）`（最多两行，超出省略） |
| 字段区 | `modelName` | `—`（模型 id 存 `model`，展示用名字） |
| 字段区 | `skills`（数组） | `—`；有值时显示「N 个」+ 名称标签组 |
| 字段区 | `mcp`（数组） | `—`；有值时显示「N 个」+ 名称标签组 |
| 字段区 | `updatedAt`（毫秒时间戳） | `-` |
| 字段区 | `workspacePath` | `—`（单行省略，hover 看全） |
| 操作区 | — | 编辑 / 删除 |

- 卡片网格：`repeat(auto-fill, minmax(300px, 1fr))`，与 Skill 中心同一套视觉。

## 4. 弹窗（新增 / 编辑共用）—— `components/AgentFormDialog.vue`

**单页滚动的分区式布局**（不是多 TAB）：弹窗体从上到下依次是
「基本信息 → 资源绑定 → 说明」，分区之间用一条分隔线隔开。

```
┌ 头部：新增智能体 / 编辑智能体 + 副标题 + 关闭 ┐
├ 主体（可滚动，max-height 70vh）───────────────┤
│  ▎基本信息                                    │
│    智能体名称（必填，≤100，带字数统计）        │
│    系统提示词（textarea）                      │
│  ──────────────────────────────              │
│  ▎资源绑定                                    │
│    绑定模型（单选下拉，可清空 = 解绑）          │
│    [绑定 SKILL] [绑定 MCP]  ← 子页签           │
│      多选下拉 + 已选标签（每个带 × 可解绑）      │
│  ──────────────────────────────              │
│  说明（textarea，≤500，带字数统计）            │
├ 底部：取消 ······ 保存 / 创建 ────────────────┤
```

### 4.1 字段

| 字段 | 绑定 | 校验 | 说明 |
|------|------|------|------|
| 智能体名称 | `form.name` | **必填**，≤100 字符 | 带 `show-word-limit` 字数统计 |
| 系统提示词 | `form.system_prompt` | 选填，多行 textarea | 写入配置的 `system_prompt` 字段 |
| 绑定模型 | `form.model` | 单选下拉，**可清空**（= 不绑定） | 保存的是模型 id |
| 绑定 SKILL | `form.skills` | 多选 | 选项来自 `GET /api/skills?projectId=` |
| 绑定 MCP | `form.mcp` | 多选 | 选项来自 `GET /api/mcps?projectId=` |
| 说明 | `form.description` | 选填，≤500 字符 | 带 `show-word-limit` 字数统计 |

- 表单用 `label-position="top"`（标签在输入框**上方**，与参考稿一致）。
- 提交时整体写回：`{name, description, system_prompt, model, skills, mcp}`。

### 4.2 新增 / 编辑的行为

| 模式 | 弹窗内容 | 提交 |
|------|----------|------|
| 新增（`mode="create"`） | **字段全空**（名称 / 说明 / 提示词 / 模型 / 绑定项都清空） | `POST /api/agents`，后端建 `.aiqe/agents/agent_<时间戳>/` 目录 + 插数据库记录 |
| 编辑（`mode="edit"`） | **回显列表行的原值**（含已绑定的模型 / Skill / MCP） | `PUT /api/agents/{id}`；改名只改配置里的名称，**工作空间目录不动** |

- 打开 / 切换弹窗由 `watch([modelValue, mode, agent?.id])` 驱动：
  新增走 `resetForCreate()`（全空），编辑走 `fillForEdit()`（回显）。
- 每次打开都会重新拉候选项（`modelApi.list()` / `skillApi.list()` / `mcpApi.list()`）。

### 4.3 已失效的绑定项

绑定的模型 / Skill / MCP 被从中心删掉后，候选项里会**补一条**标着「已失效」的选项，
保证编辑弹窗能正确回显已有绑定（否则 el-select 会显示成裸 id）。

- 这批「已失效」项是**打开弹窗时的快照**（`missingModels` / `missingSkills` / `missingMcps`），
  不是实时依赖 `form.skills` —— 否则用户每勾选一次选项列表就重建，展开中的下拉框会被干扰。
- 拉候选项带**序号守卫**（`optionsSeq`）：连续开关弹窗时，先发出的响应后到不会覆盖后开的那次。

### 4.4 样式要点

- 弹窗 Teleport 到 body → 弹窗外壳样式用 `:global(.el-dialog.agent-dialog …)` 限定，
  **`:global()` 必须包住整条选择器**（否则 scoped 编译器会把 `html[data-theme=light]` 前缀丢掉）。
- 分区标题 `.section-title` 左侧一根 `--color-primary` 竖条（呼应全局 `.page-header`）。
- 子页签 `.tab-btn` 下划线式，激活态用 `--color-primary`。
- 已选标签 `.tag` + `.tag-close`（× 解绑），浅色模式有单独配色。
- 表单用 `reactive()`，模板里一律 `form.xxx`（**不要写 `form.value.xxx`**）。

## 5. 删除

`ElMessageBox.confirm` 二次确认（提示里带上要删的工作空间目录）→ `DELETE /api/agents/{id}` → 重新拉列表。

## 6. 状态处理

- 列表接口失败 → 清空列表 + `ElMessage.error` 提示。
- 切项目（`watch(projectId)`）→ 重新拉该项目的智能体。
- `onActivated` → 重新拉一次（keep-alive 缓存住的列表要刷新「更新时间 / 数量徽章」）。
- 候选项拉取失败（某个中心还没数据 / 报错）→ 静默降级成空列表，不影响弹窗其它字段。

## 7. 主题

- 浅色模式文字必须是黑色（全局 `tech-theme.css` 已把 `--color-text-3` 设为 `#000000`）。
- 标签徽章在浅色模式下用对应的浅色配色（`html[data-theme="light"]` 覆写）。
- 不用 emoji 当图标，用 Element Plus Icons。
