# knowledge_context 模块规范（对话里的「知识库选择 + 自动注入」）

> 目标：让用户在 AI 对话里勾选项目知识库里的**文件夹**，
> 发消息时把这些文件夹告诉智能体，让智能体自己去读那些文件。
> **不做向量化、不建索引、不分块** —— 注入的是路径，内容由智能体自己 Read。

## 1. 定位

这是一个**库模块**（没有 router，不在 `registry.py` 注册），
被 `app/modules/chat/service.py` 调用 —— 与 `chat/workspace.py`、
`chat/record_store.py` 同样的用法：模块之间单向依赖，chat → knowledge_context。

```
前端（对话页的知识库选择器）
   │  勾选「AI-知识库」下的文件夹（相对路径）
   ▼
POST /api/chat/stream  { message, knowledge_paths: ["需求文档知识库"] }
   │
   ▼
chat.service.prepare_run()
   │  knowledge_context.resolve_folders()   ← 路径安全解析
   │  knowledge_context.build_injection()   ← 拼注入指令
   ▼
UserMsg("原始问题\n\n任务执行需要参考以下知识库内容：\n    1. D:/.../AI-知识库/需求文档知识库\n    ...")
```

## 2. 知识库根目录

`<项目工作空间>/AI-知识库/` —— 定义在 `knowledge.service.KB_ROOT`，
**本模块不重复定义**，路径解析直接复用 `knowledge.service.kb_safe_join`
（底层是 `workspace.service.safe_join`）。

| 规则 | 处理 |
|------|------|
| 绝对路径（`C:/...`、`/xxx`） | 跳过（记 warning） |
| `..` 目录穿越 | 跳过（记 warning） |
| 解析后越出 `AI-知识库/` | 跳过（`safe_join` 二次防护） |
| 目标不存在 / 不是文件夹 | 跳过（记 warning） |
| 重复路径 | 只保留一次 |
| 知识库根目录不存在 | 返回空列表，**不创建**它 |

> 为什么「非法路径跳过」而不是抛异常：文件夹可能刚被用户删掉，
> 选中的清单还没刷新 —— 这种情况下**不该打断对话**。

## 3. 对外能力

| 函数 | 入参 | 出参 |
|------|------|------|
| `resolve_folders(workspace_path, rel_paths)` | 项目工作空间 + 相对路径列表 | `[{name, path, absPath}]` |
| `build_injection(folders)` | 上一步的结果 | 注入指令文本（没选 → 空串） |

**`rel_paths` 里空串 = 知识库根目录**（整个知识库）。
列表非空 = 有勾选；列表为空 = 没勾选（不注入，行为与原来完全一致）。

`absPath` 统一用**正斜杠**（`Path.as_posix()`）：Windows 上反斜杠在提示词里
容易被模型读岔。

## 4. 注入指令格式

```
任务执行需要参考以下知识库内容：
    1. D:/.../AI-知识库/需求文档知识库
    2. D:/.../AI-知识库/接口文档知识库
请优先读取并依据上述知识库中的相关内容完成任务；引用结论时注明来源文件。
```

指令**追加在用户消息后面**（不是系统提示词）——
产品要求它「附加到用户输入上一并发送给智能体」。

追加时机：在 `prepare_run()` 里，**`/技能` 命令解析之后**
（命令前缀要先摘掉，否则注入块会被当成命令的一部分）。

## 5. 文件结构

```
app/modules/knowledge_context/
├── SPEC.md       # 本文件
├── __init__.py
└── service.py    # resolve_folders() + build_injection()
```

## 6. 测试

`tests/test_chat_kb.py`：

- `resolve_folders`：正常路径 / 空串=根目录 / 嵌套路径 / 路径穿越被跳过 /
  绝对路径被跳过 / 不存在被跳过 / 传文件不是文件夹被跳过 / 重复去重 /
  知识库根不存在时返回空且不建目录 / 没有工作空间返回空
- `build_injection`：格式（编号 + 路径 + 结尾那句）/ 空列表返回空串
- 端到端：带 `knowledge_paths` 发消息 → 智能体收到的消息里有注入块；
  不带 → 消息原样（行为不变）
- 鉴权：不带 token → 401
