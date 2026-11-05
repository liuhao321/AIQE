# knowledge 模块规范（AIQE 知识库）

> 目标：在平台里管理「项目知识库」——按文件夹分类存放测试文档 / 规范 / 资料。
> 前端页面：`aiqe/web/src/modules/knowledge/`（路由固定 `/knowledge`）。

## 1. 落盘位置

```
<project.workspace_path>/AI-知识库/
  ├── <子目录>/
  │   └── <文档文件>
  └── <文档文件>
```

- `project.workspace_path` 来自 `projects` 表（顶栏项目切换器选中的那个项目），
  由 `environment.router._resolve_workspace(db, projectId)` 解析（与 `function` / `record_center` 一致）。
- `AI-知识库` 根目录**懒创建**：第一次访问时 `kb_root()` 自动 `mkdir`，
  **不改** `workspace/presets.py` 的预置目录列表（零侵入原则）。

## 2. 安全边界

所有相对路径都相对「`AI-知识库` 根」解析，复用 `workspace.service.safe_join`：

| 规则 | 处理 |
|------|------|
| 绝对路径（`C:/...`、`/xxx`） | 拒绝 → `BizException` |
| `..` 目录穿越 | 拒绝 → `BizException` |
| 解析后越出 `AI-知识库/` | 拒绝（`safe_join` 二次防护） |
| 文件名带路径 | 只取 basename |
| 文件名含 `/ \ : * ? " < > \|` | 拒绝（`workspace.service.validate_name`） |
| 文件名是 `.` / `..` / 以空格或点结尾 | 拒绝（Windows 非法名） |
| 单次上传 > 20MB | 拒绝 |

## 3. 接口（前缀 `/knowledge`，都在 `/api` 下）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/knowledge/tree?projectId=` | 文件夹树（**只含目录**）+ 全库统计 `totalDirs` / `totalFiles`，左侧树用 |
| GET | `/knowledge/list?projectId=&path=` | 当前目录条目 `{root, path, dirs[], files[]}` |
| POST | `/knowledge/mkdir?projectId=` | body `{parent_path, folder_name}` |
| POST | `/knowledge/upload?projectId=` | multipart：`path` / `overwrite` / `files` |
| DELETE | `/knowledge/entry?projectId=&path=` | 删除文件或**空**文件夹 |

- 统一响应 `{ok, message, data}`；业务失败抛 `BizException`（HTTP 200 + `ok:false`）。
- 全部要求登录（`get_current_user`）。
- **请求体字段用 snake_case**（`parent_path` / `folder_name`），响应体 camelCase（`modifiedAt`）。
  > 请求体没用 `name`：`error_handler._FIELD_NAMES` 会把 `name` 翻译成「姓名」，
  > 报错会变成「姓名长度不能少于 1 个字符」这种错位提示。

## 4. 业务规则

| 操作 | 规则 |
|------|------|
| 列目录 | 目录在前、文件在后；同级按中文 collation 排序；`.` 开头的隐藏项不显示 |
| 建文件夹 | 父目录必须存在；同名冲突拒绝；**不能删/建到知识库根之外** |
| 上传 | 同名默认拒绝（`overwrite=true` 覆盖）；与目录同名也拒绝 |
| 删除 | 文件直接删；**目录必须为空**（拒绝递归删，避免误删整棵子树）；知识库根目录本身不可删 |

## 5. 文件结构

```
app/modules/knowledge/
├── SPEC.md       # 本文件
├── __init__.py
├── schemas.py    # Pydantic 入参（KnowledgeMkdirIn）
├── service.py    # 业务逻辑（路径解析 / 树 / 列目录 / 建目录 / 上传 / 删除）
└── router.py     # /api/knowledge/*
```

## 6. 测试

`tests/test_knowledge.py`（用 `tmp_path` + `monkeypatch` 重定向 `WORKSPACE_ROOT`，不碰真实工作空间）：

- tree：只含目录、递归、隐藏项过滤、中文排序、全库 `totalFiles` 统计
- list：目录在前文件在后、路径穿越被拒
- mkdir：成功 / 重名 / 非法名 / 父目录不存在
- upload：单个 / 多个 / 重名拒绝 / `overwrite=true` 覆盖 / 超 20MB 拒绝
- delete：文件 / 空目录 / 非空目录拒绝 / 根目录拒绝
- 鉴权：不带 token → 401
