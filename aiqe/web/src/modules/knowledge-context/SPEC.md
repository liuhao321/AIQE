# knowledge-context 模块规范（对话里的「知识库选择」）

> 对话页顶部的一个入口：浏览当前项目知识库（`<项目工作空间>/AI-知识库/`）的
> **文件夹**结构，勾选一个或多个，页面上只读展示「已选清单」。
> 发消息时这些路径会随请求发给后端，由后端追加到用户消息里，
> 让智能体自己去读那些文件（**不向量化 / 不建索引 / 不分块**）。

## 1. 定位

这是一个**组件模块**（没有路由，不在 `modules/index.js` 注册），
组件挂在 AI 对话页里用 —— 与 `prompt-center/components/PromptQuickPicker.vue`
同样的用法。

```
src/modules/knowledge-context/components/KnowledgePicker.vue
```

后端契约见 `aiqe/backend/app/modules/knowledge_context/SPEC.md`。

## 2. 数据来源

| 用途 | 接口 |
|------|------|
| 文件夹树（**只含目录**） | `GET /api/knowledge/tree?projectId=`（知识库模块的接口，直接复用） |
| 选中的文件夹 → 发给后端 | 聊天请求里的 `knowledge_paths`（相对「AI-知识库」根的路径） |

**不新开接口**：知识库模块已经有「只含目录」的树，正好就是选择器要的。

## 3. 交互

| 元素 | 行为 |
|------|------|
| 「知识库」按钮 | 打开弹层（`el-popover`），里面是一棵带复选框的文件夹树 |
| 树的复选框 | `check-strictly`（父子互不影响）、`show-checkbox`；根节点「AI-知识库」也可选（= 整个知识库） |
| 「清空」 | 清掉全部勾选（没有勾选时按钮禁用） |
| 「已选 N 个」 | 按钮右侧的计数 |
| **已选清单** | 按钮下方的一排标签（`el-tag`），**只读展示**，改选去弹层里做 |

**勾了根节点就不列子文件夹** —— 根已经包含它们了（`selected` 计算属性里处理）。

## 4. 状态归属

选中的路径存在 **`stores/chat.js`**（`knowledgePaths`），因为发消息时要用。

| 函数 | 作用 |
|------|------|
| `loadKnowledgePaths(projectId)` | 读回某个项目记住的选择 |
| `setKnowledgePaths(paths)` | 设置当前项目的选择（并写 localStorage） |

**按项目分别记**（`localStorage` 的 `aiqe:chat-kb-paths:<项目id>`）：
知识库是项目级的 —— A 项目的文件夹路径在 B 项目里不存在，
切项目时不能把上一个项目的选择带过去。

## 5. 与后端的约定

发消息时前端把选中的**相对路径**放进请求体：

```json
{ "message": "...", "knowledge_paths": ["需求文档"] }
```

- 空串 = 知识库根目录（整个知识库）
- **路径原样发送，不做拼接 / 不做转义** —— 后端负责解析成绝对路径
  （后端有路径安全校验，前端不重复实现）

没勾选时发 `knowledge_paths: []` → 后端**不注入**，对话行为与原来完全一致。

## 6. 文件结构

```
src/modules/knowledge-context/
├── SPEC.md                          # 本文件
└── components/
    └── KnowledgePicker.vue          # 选择器（按钮 + 弹层树 + 已选清单）
```

## 7. 本期不做

- ❌ 选中文件夹的**搜索 / 过滤**
- ❌ 在选择器里预览文件内容
- ❌ 按文件（而不是文件夹）勾选
- ❌ 知识库内容的向量化 / 索引（明确不做）
