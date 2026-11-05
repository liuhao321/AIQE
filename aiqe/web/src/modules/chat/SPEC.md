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
- **会话记录**（智能体 / 会话类型 / 工作空间目录 / 状态）由
  `stores/agentSession.js` 管（后端 `agent_sessions` 表）——
  `session_id` 就是会话记录里的 `acpSessionId`，详见
  `src/modules/agent-session/SPEC.md`
- 「新会话」按钮：**开一条新的会话记录** + 清空界面
  （**不删**服务端那份对话状态 —— 历史会话还要能点回来继续聊）

## 3. 工作空间绑定

发消息时带上**当前项目**的 id（`useCurrentProjectStore().currentProjectId`），
后端就会给 Agent 挂上受限于该项目目录的文件工具。
空状态里会显示「已绑定工作空间：<项目名>」。

**选了智能体也一样** —— 文件工具的根目录恒为项目工作空间，
智能体带的是能力（模型 / Skill / MCP / 提示词），不是工作目录。

### 3.1 路径显示（对话页顶部，智能体选择条下面）

「路径信息」折叠条里显示两行（`ChatBody.vue` 的 `.path-line`）：

| 行 | 内容 | 来源 |
|----|------|------|
| 工作目录 | 项目工作空间的**完整路径** | 后端 `start` 帧的 `workspace`；没发过消息时用 `projectStore.currentProject.workspacePath` 兜底 |
| 对话归档 | 智能体自己的目录（选了智能体才有） | 后端 `start` 帧的 `record_dir`；兜底 = 项目路径 + 智能体的相对 `workspacePath` |

路径太长时靠 `word-break: break-all` 换行，`title` 属性里是完整路径（可悬停看）。
后端回报的路径最准（它知道解析后的绝对路径），前端拼的只是「还没发消息时」的占位。

## 4. 交互

| 行为 | 规则 |
|------|------|
| 发送 | Enter 发送；Shift+Enter 换行；也可点「发送」 |
| 发送中 | 输入框禁用、状态栏「思考中…」、Agent 位置三点动画、按钮变「停止」 |
| 停止 | 点「停止」中断当前请求（AbortController），已收到的内容保留 |
| 新会话 | 清空上下文（见 §2） |
| 提示词快捷选择 | 输入区「提示词」按钮 → 选一条提示词插到输入框最前面（详见 `prompt-center/SPEC.md` §3） |
| 滚动 | 新消息/流式增量自动滚到底；用户手动上翻时不强行拽回 |
| 时间 | 每条消息带 `HH:MM:SS` 时间戳 |

### 4.1 模型不可用 → 直接提示用户

模型调用失败（最常见：网关上没给这个模型配渠道 → 503 `model_not_found`）时：

| 层 | 表现 |
|----|------|
| 气泡 | 显示 `⚠️ <后端给的文案>`，**整段立刻显示**（不逐字） |
| 弹窗 | `ElMessageBox` 标题「模型不可用」，正文同气泡，带一个「**去模型中心**」按钮 |

后端已经把网关的原始报错翻译成人话
（见 `aiqe/backend/app/modules/chat/SPEC.md` §4.2），前端只负责把它显出来
并给一条「去模型中心」的路（`router.push('/model')`）。

**错误必须整段显示**：逐字动画只由 `delta` 启动（`onDelta` → `ensureReveal`）。
一次 delta 都没有时动画根本没跑，`shown` 停在 0 → 气泡渲染成**空白**，
用户只看到一条空消息加一个闪烁的光标。所以 `onError` 里要把
`shown` / `revealed` 直接设成内容长度。

`stores/chat.js` 的 `send()` 会把错误文案**返回**给调用方
（成功返回空串）—— store 不碰 UI（弹窗由 `ChatBody.vue` 弹）。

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

**输入框区域**（底部操作栏左侧）的下拉框列出「模型中心」里配好的模型，
发消息时把选中的那条**模型配置 id** 一起发给后端（后端据此去取配置、构建对应的模型）。

| 位置 | 行为 |
|------|------|
| 下拉框 | 输入框操作栏左侧。选项显示「名称 + 模型代码 · 接口类型」，默认的那条带「默认」标记 |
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

## 6.1 智能体选择

**对话页顶部**（顶栏下面一行）有一个「智能体选择」下拉框，列出**当前项目**下的
所有智能体（来自「智能体中心」的 `.aiqe/agents/`）。组件在
`src/modules/agent-session/components/AgentPicker.vue`。

| 位置 | 行为 |
|------|------|
| 下拉框 | 对话页顶部。第一个选项是「默认对话」（`value=''`），后面是各个智能体，选项显示「名称 + 绑定的模型名」 |
| 只读展示 | 选中后，下拉框右边显示：**模型**（绑定的模型名）/ **Skill 数** / **MCP 数**，有系统提示词时再加一个「系统提示词」标签（tooltip 看开头 200 字） |
| 默认选中 | 上次在这个项目下选的（还在） → 没有就默认对话 |
| 记住选择 | 存在 `localStorage` 的 `aiqe:chat-agent-id:<项目id>`（**按项目分别记**，切项目不互相冲掉） |
| 切项目 | 智能体按项目隔离 → 自动重新拉，自动切到那个项目记住的选择 |
| 没有智能体 | 下拉框禁用，提示「当前项目没有智能体」 |

**数据来源**：`GET /api/agents?projectId=xxx`（智能体中心的列表接口），
在 `stores/chat.js` 的 `loadAgents()` 里拉。列表项里已经带了
`modelName` / `skills` / `mcp` / `systemPrompt`，所以只读展示不用再调别的接口。

**发消息时**：把选中的智能体 id 一起发给后端（`agent_id`），
后端按智能体的配置装配（绑定模型 / Skill / MCP / 系统提示词），
**文件工具的根目录不变**（仍是项目工作空间），
但对话全文会**归档到该智能体自己的目录**（`.aiqe/agents/agent_<时间戳>/`），
细节见 `aiqe/backend/app/modules/chat/SPEC.md` §3、§4.1。

**和模型下拉框的关系**：智能体自己绑了模型 → **以智能体的为准**，
此时顶部的模型下拉框置灰（选了也没用，避免误导）。智能体没绑模型 → 照常用顶部下拉框。

**切换智能体会清空当前对话**：智能体决定了对话的**归档目录**和用哪些能力，
跨智能体复用同一段上下文会把记录写错地方。
切换后下一次发消息时开一条新会话记录（见 `src/modules/agent-session/SPEC.md`）。

后端 `start` 事件里会回传实际使用的智能体名（`agent`），没选智能体时是空串。

## 6.1.1 知识库选择（对话页顶部）

对话页顶部（智能体选择旁边）有一个「知识库」按钮，
点开是一棵**只含文件夹**的知识库树，可以勾选一个或多个。
组件在 `src/modules/knowledge-context/components/KnowledgePicker.vue`。

| 位置 | 行为 |
|------|------|
| 按钮 | 打开弹层，里面是带复选框的文件夹树（数据来自 `GET /api/knowledge/tree`） |
| 勾选 | `check-strictly`（父子互不影响）；根节点「AI-知识库」也可选（= 整个知识库） |
| 已选清单 | 按钮下方的一排标签，**只读展示**（改选去弹层里做） |
| 记住选择 | `localStorage` 的 `aiqe:chat-kb-paths:<项目id>`（**按项目分别记**） |
| 切项目 | 换一棵知识库树，换一份选择（知识库是项目级的） |

**发消息时**：把选中的文件夹（相对「AI-知识库」根的路径）放进请求体的
`knowledge_paths` 一起发给后端。后端把**路径**追加到用户消息后面，
智能体自己去读那些文件 —— **不做向量化 / 不建索引 / 不分块**。

没勾选时发 `knowledge_paths: []` → 后端不注入，对话行为与原来完全一致。

细节见 `src/modules/knowledge-context/SPEC.md`，
后端契约见 `aiqe/backend/app/modules/chat/SPEC.md` §3.3。

## 6.2 智能体绑定的能力（输入框区域）

输入框正上方只读展示当前智能体绑的 **Skill 名称列表** 和 **MCP 名称列表**
（`AgentCapabilityChips.vue`，标签 / chip 形式）。切换智能体时随之刷新。
没有绑定时显示「该智能体没有绑定 Skill / MCP」。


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
│   ├── ChatBody.vue          # 对话主体（面板 / 整页共用）+ 顶部智能体选择条 + 路径行 + 历史入口
│   ├── ChatPanel.vue         # 右侧停靠面板（含折叠）
│   └── MarkdownBlock.vue     # Markdown 渲染 + 代码高亮
└── views/
    └── ChatView.vue          # 整页（/workspace/chat）

src/api/chat.js               # chatApi.send() / chatApi.stream() / chatApi.deleteSession()
src/api/model.js              # modelApi.list() / modelApi.providers()（模型中心）
src/api/agent.js              # agentApi.list()（智能体中心）
src/stores/chat.js            # 对话状态 + 面板开关 + 会话持久化 + 模型选择 + 智能体选择 + 路径 + 知识库选择

src/modules/agent-session/    # 智能体选择 + 会话管理（组件挂在对话页里用）
src/stores/agentSession.js    # 会话记录 + 历史列表
src/modules/knowledge-context/ # 知识库选择（组件挂在对话页里用）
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

- ❌ 重新生成 / 编辑消息 / 复制按钮
- ❌ 拖拽上传附件给 Agent
- ❌ 模型的"连接测试"按钮
- ❌ 会话改名 / 搜索（见 `src/modules/agent-session/SPEC.md`）
