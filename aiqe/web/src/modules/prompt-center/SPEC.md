# prompt-center 模块规范（前端提示词中心）

> 目标：维护平台常用的系统提示词（后端接口见 `aiqe/backend/app/modules/prompt_center/SPEC.md`），
> 并在**对话输入框旁**提供快捷选择，一键把提示词插进输入框。
> 本期范围：**列表 / 新增 / 编辑 / 删除 + 对话快捷选择**。

## 1. 文件

```
src/modules/prompt-center/
├── SPEC.md                        ← 本文件
├── routes.js                      ← 路由 /prompt-center（顶栏入口，不占侧栏）
├── views/PromptCenter.vue         ← 提示词管理页（表格 + 弹窗表单）
└── components/
    └── PromptQuickPicker.vue      ← 对话输入框旁的「提示词」快捷选择器
```

- 路由固定 `/prompt-center`，**只从顶栏 header 进**，不进侧栏菜单
  （`modules/index.js` 的 `HIDDEN_MENU_MODULES` 里登记了 `prompt-center`）。
- 数据接口：`src/api/prompt.js` → `GET/POST/PUT/DELETE /api/prompts`。

## 2. 管理页（/prompt-center）

### 2.1 布局

照「模型中心」的路子：

| 区域 | 内容 |
|------|------|
| 操作栏 | 标题 + 条数 + 悬停说明；右侧「刷新」「新增提示词」 |
| 表格 | 名称 / 内容摘要 / 更新时间 / 操作 |
| 弹窗 | 提示词名称（必填，单行）+ 提示词内容（必填，多行 textarea） |

- 「内容摘要」列显示后端给的 `contentSummary`（正文压成一行、截断 60 字），
  **悬停显示完整正文**（tooltip 里用 `white-space: pre-wrap` 保留换行）。
- 「操作」列：编辑 / 删除。删除走 `ElMessageBox.confirm` 二次确认。
- 弹窗表单 `label-width="110px"`（"提示词名称" 5 个字，90px 会被压成竖排两行）。

### 2.2 表单校验

前端 `el-form` rules 只做「必填 + 名称 ≤100 字」；**真正的校验在后端 service 层**
（原因见后端 SPEC §3：通用字段名 `name` 在 `error_handler` 里被翻译成「姓名」，
schema 层报错会变成「姓名长度不能少于 1 个字符」这种错位提示）。

## 3. 对话快捷选择（PromptQuickPicker）

挂在 `ChatBody.vue` 的输入区（`.chat-input-actions`），**右侧面板和整页 `/workspace/chat` 共用**
（两个形态用同一个 `ChatBody.vue`）。

```html
<PromptQuickPicker v-model="input" :disabled="chat.sending" @open="slashDismissed = true" @picked="focusInput" />
```

### 3.1 交互

| 行为 | 规则 |
|------|------|
| 打开 | 点「提示词」按钮 → 弹层向上展开，**每次打开都重新拉** `/api/prompts`（提示词中心可能刚改过） |
| 列表 | 每行 = 名称 + 内容摘要；↑↓ 移动、Enter 插入、Esc 关闭；鼠标悬停高亮 |
| 空态 | 「提示词中心还没有提示词」+「去提示词中心」按钮（跳 `/prompt-center`） |
| 插入 | 提示词内容插到**输入框最前面**（当系统提示词前缀用），用户原有的话保留在后面 |
| 插入后 | 焦点回到输入框、光标停在最后（`focusInput()` → `setSelectionRange`） |
| 与 `/技能` 面板 | 打开提示词弹层时置 `slashDismissed = true`，避免两个弹层叠在一起 |

### 3.2 插入语义

```
输入框已有内容：  [提示词内容] \n\n [用户原来写的话]
输入框为空：      [提示词内容]
```

提示词是**系统提示词**，用户的话是**具体诉求**，所以提示词放前面。

### 3.3 主题

- 浅色模式下弹层用白底（`html[data-theme='light'] .prompt-popover`），
  文字一律走 `--color-text*` 变量 —— 浅色主题下这些变量都是 `#000000`（全局已保证）。

## 4. 后端依赖

- 表：`prompts`（后端启动时 `ensure_schema()` 自动建，只建表不动数据）
- 接口：`/api/prompts`，统一响应 `{ok, message, data}`
- 响应字段是 camelCase（`contentSummary` / `updatedAt`），
  **请求体用 snake_case**（`name` / `content`）
