# chat 模块规范（前端 AI 对话）

> 对话 UI 挂在**窗口右侧**（挤压式面板，默认展开，可折叠）；
> 同时保留一个整页路由 `/workspace/chat` 方便看长内容。
> 后端契约见 `aiqe/backend/app/modules/chat/SPEC.md`。

## 1. 两种形态，同一段对话

```
┌──────────┬──────────────────────────┬───────────────┐
│  侧栏     │      主内容区              │  AI 对话面板   │
│          │  （面板展开时被挤窄）        │  420px        │
└──────────┴──────────────────────────┴───────────────┘
                ▲ 整页路由 /workspace/chat 也用同一段对话
```

- **右侧面板**（`ChatPanel.vue`）：挂在 `MainLayout` 的 `.app-body` 里，
  `.app-body` 本来就是 `display:flex`，所以它天然停靠在右边并把主内容区挤窄
- **整页**（`views/ChatView.vue`）：路由 `/workspace/chat`，给需要大画布的场景
- 两边共用 `stores/chat.js`，看到的是同一段对话

**折叠**：面板头部的 `»` 按钮收起，右侧留一条竖标签（写「AI 对话」竖排），
点它再展开；顶栏也有一个切换按钮（展开时高亮）。
展开 / 收起的选择记在 `localStorage`（`aiqe:chat-panel-open`），默认展开。

## 2. 会话状态

- 后端按 `session_id` 存 AgentScope 的 `AgentState`（对话上下文）
- 前端把 `session_id` + 消息列表一起存 `localStorage`
  （`aiqe:chat-history:<用户id>`），刷新页面能接上上下文
- 后端新建会话时在 `start` 事件里回传 `session_id`，前端记下来
- 「新会话」按钮：清空界面 + 丢掉 session_id + 调 `DELETE /api/chat/sessions/{id}`

## 3. 工作空间绑定

发消息时带上**当前项目**的 id（`useCurrentProjectStore().currentProjectId`），
后端就会给 Agent 挂上受限于该项目目录的文件工具。
空状态里会显示「已绑定工作空间：<项目名>」。

## 4. 交互

| 行为 | 规则 |
|------|------|
| 发送 | Enter 发送；Shift+Enter 换行；也可点「发送」 |
| 发送中 | 输入框禁用、状态栏「思考中…」、Agent 位置三点动画、按钮变「停止」 |
| 停止 | 点「停止」中断当前请求（AbortController），已收到的内容保留 |
| 新会话 | 清空上下文（见 §2） |
| 滚动 | 新消息/流式增量自动滚到底；用户手动上翻时不强行拽回 |
| 时间 | 每条消息带 `HH:MM:SS` 时间戳 |

## 5. 流式

`src/api/chat.js` 的 `chatApi.stream()` 调后端 `POST /api/chat/stream`。

**为什么不用 `EventSource`**：EventSource 不能自定义请求头，带不了 `Authorization`，
所以用 `fetch` + `ReadableStream` 自己解析 SSE 帧；token 仍从 `api/http.js` 的
`getToken()` 取，401 的处理与 `http.js` 一致（清 token + 跳登录页）。

**逐字显示**：上游模型（MiniMax）不是逐 token 返回的，一次会吐一整段。
后端 SSE 协议本身是真流式，但为了让「一个字一个字出现」的观感，前端在收到整段后
按固定速度（约 45 字/秒）逐步揭示；揭示期间用纯文本渲染，避免半截 Markdown 抖动，
揭示完成后再切换成 Markdown。

## 6. 模型选择

对话头部的下拉框列出「模型中心」里配好的模型，发消息时把选中的那条
**模型配置 id** 一起发给后端（后端据此去取配置、构建对应的模型）。

| 位置 | 行为 |
|------|------|
| 下拉框 | 顶部右侧，「新会话」按钮左边。选项显示「名称 + 模型代码 · 接口类型」，默认的那条带「默认」标记 |
| 默认选中 | 上次选的（还在） → 「设为默认」的那条 → 第一条 |
| 记住选择 | 存在 `localStorage` 的 `aiqe:chat-model-id` |
| 切换后 | **后续**发消息用新选的模型（已发出的那一轮不受影响） |
| 模型中心为空 | 下拉框禁用，提示「模型中心未配置」；后端回退到 `.env` 的模型配置 |

**数据来源**：`GET /api/models`（列表）+ `GET /api/models/providers`（接口类型中文名），
在 `stores/chat.js` 的 `loadModels()` 里合并（给每条模型补一个 `providerLabel`）。

**两个标签的区别**：
- 下拉框 = "我想用哪个模型"（本地选择，发消息时带上去）
- 标题旁的模型名标签 = "这次实际用了哪个"（后端 `start` 事件回传的模型代码）

面板形态（420px 宽）下拉框收窄到 132px，并隐藏"实际使用的模型"标签，避免挤爆。

## 7. 内容渲染

| 角色 | 渲染方式 |
|------|----------|
| 用户 | 纯文本，`white-space: pre-wrap` 保留换行 |
| Agent | Markdown（`marked`）+ 代码块高亮（`highlight.js`） |

**安全**：LLM 返回的内容是不可信输入。`modules/chat/markdown.js` 用独立的 `Marked`
实例并覆写 `renderer.html`，把原始 HTML 全部转义，避免 `v-html` 造成 XSS。

**代码高亮**：只注册常用语言（js/ts/python/bash/json/xml/css/sql/yaml/java/go 等），
避免打包体积暴涨；深色主题用 `atom-one-dark`，浅色主题由 `styles/hljs-overrides.css`
接管配色，浅色下代码块背景改浅底。

## 8. 文件结构

```
src/modules/chat/
├── SPEC.md                   # 本文件
├── routes.js                 # 路由 /workspace/chat + 菜单项「AI 对话」
├── markdown.js               # Markdown 渲染（独立 Marked 实例 + HTML 转义）
├── components/
│   ├── ChatBody.vue          # 对话主体（面板 / 整页共用）+ 模型选择下拉框
│   ├── ChatPanel.vue         # 右侧停靠面板（含折叠）
│   └── MarkdownBlock.vue     # Markdown 渲染 + 代码高亮
└── views/
    └── ChatView.vue          # 整页（/workspace/chat）

src/api/chat.js               # chatApi.send() / chatApi.stream() / chatApi.deleteSession()
src/api/model.js              # modelApi.list() / modelApi.providers()（模型中心）
src/stores/chat.js            # 对话状态 + 面板开关 + 会话持久化 + 模型选择
```

## 9. 注册

`src/modules/index.js` 的 `modules` 数组加一行（菜单显示在「AI 自动化」之后）：

```js
import chatModule from './chat/routes.js'
// ...
chatModule,
```

`MainLayout.vue` 里挂载面板 + 顶栏切换按钮：

```vue
<ChatPanel />
```

## 10. 本期不做

- ❌ 会话列表（后端接口已就绪，界面没做）
- ❌ 重新生成 / 编辑消息 / 复制按钮
- ❌ 拖拽上传附件给 Agent
- ❌ 模型的"连接测试"按钮
