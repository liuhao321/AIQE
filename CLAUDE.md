# CLAUDE.md - AI Agent 协作规范

> 本文件约束所有 AI Agent（包括 Claude Code）在此仓库工作时必须遵守的规则。**所有生成的代码必须遵守对应的规范文件**。

## 🚨 强制规范（必读）

AI Agent 在本仓库生成任何代码前，**必须先阅读并遵守**对应的规范文件：

| 范围 | 规范文件 | 必读章节 |
|------|----------|----------|
| 前端（Part2/web） | [`Part2/web/WEB_PROJECT.md`](Part2/web/WEB_PROJECT.md) | §1 技术栈、§4 模块化、§5 API 调用、§11 主题 |
| 后端（Part2/backend） | [`Part2/backend/BACKEND_PROJECT.md`](Part2/backend/BACKEND_PROJECT.md) | §1 技术栈、§4 模块化、§5 API 设计、§7 安全、§9 测试 |

## 📁 项目结构

```
Phase3/
├── Part1/                  # 纯 HTML/CSS/JS 静态后台（深色科技风）
├── Part2/
│   ├── web/                # Vue 3 + Vite + Element Plus 前端
│   │   └── WEB_PROJECT.md   # 前端规范 ← 必读
│   └── backend/            # FastAPI + MySQL 后端
│       └── BACKEND_PROJECT.md  # 后端规范 ← 必读
├── 笔记.md
└── CLAUDE.md              # 本文件
```

## ⚡ 核心规则（不可违反）

### 1. 模块化"零侵入"原则
- **新功能 = 新建模块目录 + 在注册表加一行**
- 禁止在已有模块加新功能
- 禁止修改核心目录（`core/`、`common/`、`db/`、`middleware/`）来适配新功能（除非跨切面改动）

**前端**：`src/modules/<feature>/` + `src/modules/index.js` 注册
**后端**：`app/modules/<feature>/` + `app/modules/registry.py` 注册

### 2. 主题/视觉一致性
- 浅色系所有文字必须为**黑色**（`#000000`）
- 全局规则在 `tech-theme.css` 已设置
- **不要**在浅色模式用灰色文字（对比度不够）
- 登录页（AuthLayout）有专门的浅色样式覆写

### 3. 后端 API 与前端约定
- 统一响应格式 `{ok: bool, message: str, data: any}`（与前端 `api/http.js` 约定）
- 业务失败抛 `BizException`（HTTP 仍 200，由 `error_handler.py` 转 `{ok:false}`）
- 前端用 `http.get/post/put/del` 调，**不要**直接 `fetch`

### 4. 启动方式
```bash
# 后端
cd Part2/backend && python -m app.db.init_db && python run.py   # → 127.0.0.1:7777 (默认 .env)

# 前端
cd Part2/web && npm run dev                                       # → 127.0.0.1:5173+
# Vite 代理 /api/* → 7777 后端

# 测试
cd Part2/backend && python -m pytest -p no:huace_ai_test_runner
```

### 5. 数据库约定
- 连接：`192.168.1.111:3307`，root/123456，库名 `aiqe_project`
- 表结构见 `Part2/backend/init_db.sql`
- **重要**：跑 pytest 前/后清表 + re-seed（autouse fixture 已自动）
- 调试前先 `python -m app.db.init_db` 重置

## 🛑 禁列表（绝对不做）

- ❌ 跨项目改 Part1 静态页面（Part1 是独立的）
- ❌ 在已有模块加新功能（违反零侵入）
- ❌ 浅色系用灰色文字
- ❌ 后端直接 return `fail()`（要抛异常）
- ❌ 前端直接 `fetch`（要通过 `http.js`）
- ❌ 暴露 `password_hash` 到 API 响应
- ❌ 用 emoji 作为 UI 图标（用 Element Plus Icons）
- ❌ 删除任何 `Phase1` 目录（历史项目，删了会触发权限拒绝）
- ❌ 不写 spec 文件就直接改代码

## 🤖 AI Agent 必做

1. **改代码前**：读 `WEB_PROJECT.md` 或 `BACKEND_PROJECT.md` 对应章节
2. **新功能**：用"模块化"方式（建目录 + 注册表加一行）
3. **写测试**：后端每个新接口必须有 pytest case
4. **跑测试**：改完必须 `python -m pytest` 全绿
5. **截图验证**：前端改动用 Playwright/chrome-devtools-mcp 跑一遍
6. **保持规范**：永远不写 `console.log`、调试代码、未使用的 import

## 🔧 常用命令

```bash
# 后端测试
cd Part2/backend && python -m pytest -p no:huace_ai_test_runner -v

# 重置 DB（被测试清空后）
cd Part2/backend && python -m app.db.init_db

# 前端启动
cd Part2/web && npm run dev

# 单独测试某个接口
curl -X POST http://127.0.0.1:7777/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"123456"}'

# 查看 API 文档
open http://127.0.0.1:7777/docs
```

## 📝 Git 规范

- 在 `Phase3/` 根目录做 git 操作（单一仓库）
- 提交前确保不包含：`node_modules/`、`__pycache__/`、`.env`、`*.pyc`、`.pytest_cache/`、`dist/`
- 提交信息格式：`[part2-web] 描述` / `[part2-backend] 描述` / `[phase3] 描述`

## 🔗 关键文件位置

| 用途 | 路径 |
|------|------|
| 后端启动 | `Part2/backend/run.py` |
| 后端配置 | `Part2/backend/.env` |
| 后端测试 fixtures | `Part2/backend/tests/conftest.py` |
| 前端启动 | `Part2/web/package.json` |
| 前端配置 / 代理 | `Part2/web/vite.config.js` |
| 前端 HTTP 客户端 | `Part2/web/src/api/http.js` |
| 模块注册（前端） | `Part2/web/src/modules/index.js` |
| 模块注册（后端） | `Part2/backend/app/modules/registry.py` |
| 数据库初始化 | `Part2/backend/init_db.sql` + `app/db/init_db.py` |
| 数据库连接 | 192.168.1.111:3307，root/123456，aiqe_project |
| 笔记 | `笔记.md` |

## 💡 遇到问题先查

1. **后端 404** → 检查 `app/modules/<feature>/router.py` 的 prefix 是否去掉 `/api`
2. **前端 401** → 检查 `localStorage` 里的 token（http.js 401 自动清）
3. **CDN blocked**（`SwaggerUIBundle is not defined`）→ 访问 `http://127.0.0.1:7777/docs` 验证本地资源
4. **数据库清空** → 跑 `python -m app.db.init_db` 重置
5. **端口被占** → 老 uvicorn 进程杀不掉，用 `APP_PORT=7777` 换端口
6. **pytest 报错** → 用 `-p no:huace_ai_test_runner` 禁用冲突插件
7. **TestClient 通过但浏览器 404** → 端口被老 uvicorn 占用，用新端口（如 7777）测试

## ✅ 改动前自检

- [ ] 我读了对应的 `WEB_PROJECT.md` / `BACKEND_PROJECT.md` 吗？
- [ ] 改动是否在 `modules/<feature>/` 范围内？
- [ ] 改动是否触动了已有模块的代码？（应该没有）
- [ ] 后端改动后跑 `pytest -p no:huace_ai_test_runner` 全绿？
- [ ] 前端改动后用 Playwright 跑过核心流程？
- [ ] 提交信息是否带 `[part2-web]` / `[part2-backend]` 前缀？
- [ ] **Vue 3 `reactive()` vs `ref()` 一致性**：若用 `reactive({...})` 创建状态，模板 `v-model` 和脚本都必须走 `obj.field`；**绝不能写 `obj.value.field`**（那是 `ref()` 才需要的语法，混用会让 `obj.value` 永远是 `undefined`，运行时访问 `.field` 直接 `Cannot read properties of undefined (reading 'field')`）。判定方法：搜索 `reactive(` 出现的所有声明，对应变量在 `<script>` 里只能有 `name`/`name.field`，不能有 `name.value`；反之 `ref(` 的就要 `.value`
