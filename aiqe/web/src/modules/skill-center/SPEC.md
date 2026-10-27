# skill-center 前端模块规范（Skill 中心）

> 目标：在 `/skill` 页面管理**当前项目**工作空间 `.aiqe/skills` 下的技能包。
> 本期范围：**列表 / 新增 / 删除 / 查看 / 上传技能包 / 详情编辑**。

## 1. 路由与入口

| 项 | 值 |
|----|----|
| 列表路由 | `/skill`（name = `SkillCenter`） |
| 详情路由 | `/skill/:name`（name = `SkillDetail`），`query.mode` = `view`（只读）\| `edit`（可编辑） |
| 菜单 | **无侧栏菜单入口**（加入 `HIDDEN_MENU_MODULES`） |
| 入口 | 顶栏 header 的「Skill 中心」按钮（`MainLayout.vue`），图标 `Collection` |

> `:name` 是 Skill 名称（= 目录名），vue-router 会自动做 URL 编解码，
> 中文名也能正常访问（`#/skill/中文名`）。

## 2. 列表页结构

```
.page-container
├── <WorkspaceHeader>       标题 + 说明 + 右上角存储路径（.aiqe/skills）
├── [未选项目] el-empty     引导到「项目列表」
└── [已选项目]
    ├── .toolbar.skill-toolbar
    │   ├── 左：刷新按钮 + .count-badge（共 N 个 Skill）
    │   └── 右：上传技能包 + 新增 Skill
    └── .skill-body
        └── .skill-grid     卡片网格（每张卡：图标+标题 / 描述 / 元信息 + 图标操作）
```

- **页头用共享组件** `components/WorkspaceHeader.vue`（`title` / `desc` 插槽 / `#extra` 插槽 / `path`），
  与 MCP 中心页头**完全同款**：左侧竖条标题 + 说明（行内 `.aiqe/skills` 代码），
  右上角 `.path-box` 展示工作空间路径。存储路径**只在页头出现**，
  工具栏里不再重复放路径胶囊。

### 2.1 卡片样式（对照参考稿）

网格 `repeat(auto-fill, minmax(320px, 1fr))`，间距 `20px`；卡片等高（`height: 100%`）。

| 部位 | 样式 |
|------|------|
| 卡片 | `--bg-surface` 底 + 1px `--color-border` 边框 + `--radius-lg` 圆角 + `--shadow-sm` 阴影 |
| 悬停 | 上浮 2px + 阴影加深 + 边框转 `--color-border-glow` |
| `.card-icon` | 36×36 方块：`--bg-surface-2` 底 + 1px 边框 + `--radius` 圆角 |
| `.card-title` | 15px / 600，**最多两行**（`-webkit-line-clamp: 2`），`word-break: break-all` |
| `.card-desc` | 13px，`--color-text-2`，**最多三行**，`flex-grow: 1`（把底部推下去） |
| `.card-footer` | 顶部 **1px 虚线** 分隔；左侧 `.meta-info`（时间 + 文件数，各带小图标），右侧 `.actions` |
| `.action-btn` | 32×32 纯图标按钮（`View` / `EditPen` / `Delete`），无边框无底色；悬停才出底色和边框 |
| `.action-btn.danger` | 悬停时底色转危险色（`--color-danger`） |
| `.count-badge` | 胶囊形描边徽章，数字用 `--color-primary` |

> 配色一律走项目的 CSS 变量（`--bg-surface` / `--color-text-*` / `--color-border` /
> `--color-primary`），**不写死浅色值** —— 这样深色 / 浅色主题下都成立，
> 且浅色主题的「文字必须黑色」规则由 `styles/index.css` 的变量覆盖兜底。

- 卡片操作：**查看**（跳详情页只读）、**编辑**（跳详情页可编辑）、
  **删除**（二次确认，危险色）。

## 3. 详情页结构（`SkillDetail.vue`）

```
.page-header        名称 + 模式标签（查看/编辑）+ 路径 / 更新时间 / 文件数
├── 基本信息卡       名称（只读，= 目录名不可改）+ 说明（可编辑）
├── 正文卡           SKILL.md 正文编辑器（分屏 / 源码 / 预览）+ 字数 + 保存
├── 原文卡           el-collapse → SKILL.md 全文（含 frontmatter）
└── 底部             返回列表
```

> 详情页仍用全局 `.page-header`（内容是单个 Skill 的元信息，与列表页的
> 「中心 + 存储目录」不是一回事，不套 `WorkspaceHeader`）。

- 编辑器：`textarea`（等宽字体）+ 右侧 Markdown 实时预览。
- 预览用 `modules/chat/markdown.js` 的 `renderMarkdown()` —— 它会把原始 HTML 转义，
  避免 `v-html` 的 XSS 风险。
- `mode=view` 时：正文 `readonly`、说明 `disabled`、**不显示保存按钮**。
- 名称是目录名，创建后不可改 → 用 disabled 输入框展示。

## 4. 数据来源与项目隔离

- 当前项目来自 `stores/currentProject.js` 的 `useCurrentProjectStore()`。
- 所有请求都带 `projectId`（后端据此定位工作空间）→ **天然项目隔离**。
- 列表页 `watch(projectId)`：切项目即重新拉列表。
- 详情页 `watch(projectId)`：切项目直接回列表（那个项目多半没有这个 Skill）。
- 未选项目时显示引导空态，不发请求。

## 5. 列表刷新时机

列表组件被 `MainLayout` 的 `<keep-alive>` 缓存，所以从详情页返回时**不会重新挂载**。
列表页用 `onActivated` 在每次重新激活时重新拉一次：

```js
let firstActivated = true
onActivated(() => {
  if (firstActivated) { firstActivated = false; return }  // 首次挂载 onMounted 已拉过
  load()
})
```

这样从详情页保存完返回，**更新时间 / 文件数 / 顶部统计的数量**都是最新的。

## 6. 交互

| 操作 | 行为 |
|------|------|
| 刷新 | 重新拉列表 |
| 新增 Skill | 弹窗表单（名称必填 / 描述 / 内容）→ `POST /skills` → 成功后刷新列表 |
| 上传技能包 | `el-upload`（仅 `.zip`）→ `POST /skills/upload`（FormData）→ 成功后刷新列表 |
| 查看 | 跳 `/skill/:name?mode=view` |
| 编辑 | 跳 `/skill/:name?mode=edit` |
| 保存 | `PUT /skills/:name`（说明 + 正文）→ 成功后更新本地状态、更新时间、清除「未保存」标记 |
| 删除 | `ElMessageBox.confirm` 二次确认 → `DELETE /skills/:name` → 成功后刷新列表 |

「未保存」判定：表单的 `description` / `content` 与加载时的初始值任一不同即为脏。

## 7. 状态管理注意（Vue 3）

- 表单用 `reactive({...})` → 模板里一律 `form.xxx`；**不得写 `form.value.xxx`**。
- 列表 / 弹窗开关等标量用 `ref(...)` → 脚本里 `.value`，模板里自动解包。
- 模板里用到的每个函数都必须在 `<script setup>` 里定义（漏定义会在渲染时抛
  `_ctx.xxx is not a function`，导致整个页面渲染中断）。

## 8. API 封装

统一走 `api/skill.js`（内部用 `api/http.js`，**禁止直接 fetch**）：

| 方法 | 路径 |
|------|------|
| GET | `/skills?projectId=xxx` |
| GET | `/skills/{name}?projectId=xxx` |
| POST | `/skills?projectId=xxx` |
| PUT | `/skills/{name}?projectId=xxx`（body: `{description, content}`） |
| DELETE | `/skills/{name}?projectId=xxx` |
| POST | `/skills/upload?projectId=xxx`（multipart，字段 `file`） |
