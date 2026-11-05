# knowledge 模块规范（前端知识库）

> 目标：管理「项目知识库」——按文件夹分类存放测试文档 / 规范 / 资料。
> 后端接口见 `aiqe/backend/app/modules/knowledge/SPEC.md`。
> 本期范围：**文件夹树 + 文件列表 + 新建文件夹 + 上传文档 + 删除 + 全库搜索**。

## 1. 文件

```
src/modules/knowledge/
├── SPEC.md                    ← 本文件
├── routes.js                  ← 路由 /knowledge（顶栏入口，不占侧栏）
└── views/KnowledgeBase.vue    ← 知识库页（左侧树 + 右侧列表）
```

- 路由固定 `/knowledge`，从**顶栏导航**进（`modules/index.js` 的 `HIDDEN_MENU_MODULES` 里登记了 `knowledge`，
  所以侧栏不显示入口，路由仍可直接访问 `#/knowledge`）。
- 数据接口：`src/api/knowledge.js` → `/api/knowledge/*`，**所有接口都带 `projectId`**。

## 2. 落盘位置

```
<当前项目的工作空间>/AI-知识库/
```

- 项目来自顶栏项目切换器（`stores/currentProject.js`）→ `projects.workspace_path`。
- 切换项目 → 知识库自动切到新项目的 `AI-知识库/`，并回到根目录。

## 3. 布局（参考「AI-动态函数」页 `/function`）

| 区域 | 内容 |
|------|------|
| 操作栏 | 标题「知识库」+ **全库文档数**（后端 `tree` 返回的 `totalFiles`）+ 悬停说明；右侧「刷新」「新建文件夹」「上传文档」 |
| 左侧 | 文件夹树（`el-tree`，只含目录；根节点是 `AI-知识库`） |
| 右侧 | 当前目录的条目表格（名称 / 类型 / 扩展名 / 大小 / 修改时间 / 操作）+ 面包屑 + **搜索框** |

- 目录在前、文件在后（后端已排序，前端直接拼 `dirs + files`）。
- 点击树节点 / 表格里的文件夹名 / 「进入」按钮 / 面包屑 → 都能切换当前目录。

## 4. 搜索

| 项 | 规则 |
|----|------|
| 入口 | 右侧表格上方搜索框「按文件名搜索知识库」 |
| 触发 | 输入后 **300ms 防抖** → `GET /api/knowledge/search?projectId=&keyword=` |
| 范围 | **全库**（不限当前目录），按**文件名**匹配，不区分大小写 |
| 结果 | 命中后表格切到搜索结果，并显示「搜索「kw」匹配 N 个文档」；结果里带**所在目录**列（后端 `dirPath`） |
| 截断 | 后端最多返回 200 条，`truncated` 为真时提示「仅显示前 200 条」 |
| 清空 | 清空搜索框 → 回到当前目录列表 |
| 刷新 | 增删改后若处于搜索态，会重新跑一次搜索 |

## 5. 交互

| 行为 | 规则 |
|------|------|
| 新建文件夹 | `ElMessageBox.prompt` 输入名称 → 校验非空 + 不含 `/ \ : * ? " < > \|` → 建在**当前目录**下 |
| 上传文档 | 隐藏 `<input type="file" multiple>` → 一次性 `FormData` 上传到**当前目录**；同名默认拒绝（后端报错） |
| 删除 | `ElMessageBox.confirm` 二次确认 → 文件直接删；**文件夹必须为空**，否则后端拒绝 |
| 切换项目 | `watch(currentProjectId)` → 清空当前路径 → 重新拉树 + 列表 |
| 未选项目 | 显示 `el-empty`「请先在顶栏选择项目」 |

## 6. 主题

- 文字一律走 `--color-text*` 变量（浅色主题下这些变量都是 `#000000`，全局已保证）。
- 图标全部用 Element Plus Icons，**不用 emoji**。

## 7. 状态写法

- 一律用 `ref()`，**不混用 `reactive()`**（见根 `CLAUDE.md` 的 reactive/ref 一致性要求）。
