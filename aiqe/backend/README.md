# Part2 Backend - AIQE 测试管理平台后端

> FastAPI + SQLAlchemy 2.0 + MySQL，对应 Part2 前端（Vue 3 + Element Plus）实现的后端 API 服务。

## ✨ 技术栈

- **Python 3.11** + **FastAPI 0.141** + **Uvicorn**
- **SQLAlchemy 2.0**（同步） + **PyMySQL**
- **bcrypt 4.x**（密码 hash / 校验）
- **python-jose**（JWT 签发 / 解析）
- **Pydantic 2.9**（数据校验）
- **pytest 8** + **httpx**（接口测试）

## 📁 项目结构

```
Part2/backend/
├── requirements.txt
├── pytest.ini
├── .env / .env.example
├── init_db.sql                 # 建表 SQL（init_db.py 自动执行）
├── run.py                      # 启动入口
├── README.md
│
├── app/
│   ├── main.py                 # FastAPI app + 异常处理
│   ├── config.py               # 配置（pydantic-settings）
│   │
│   ├── core/                   # 跨切面
│   │   ├── security.py         # JWT + bcrypt
│   │   ├── deps.py             # get_db / get_current_user
│   │   └── exceptions.py       # BizException 等
│   │
│   ├── common/                 # 通用工具
│   │   ├── response.py         # ok() / fail() 统一响应
│   │   └── pagination.py       # 分页参数
│   │
│   ├── db/                     # 数据库
│   │   ├── base.py             # SQLAlchemy DeclarativeBase
│   │   ├── session.py          # engine + SessionLocal
│   │   └── init_db.py          # 建表 + 种子数据
│   │
│   ├── middleware/             # 中间件
│   │   ├── cors.py
│   │   └── error_handler.py    # 统一异常 → {ok:false, message}
│   │
│   └── modules/                # 业务模块（自包含 + 自动注册）
│       ├── registry.py         # 模块聚合
│       ├── auth/               # 认证
│       │   ├── router.py / schemas.py / service.py
│       └── user/               # 用户管理
│           ├── router.py / schemas.py / service.py
│
└── tests/
    ├── conftest.py             # 客户端 + 清理 + seed admin
    ├── test_auth.py            # 13 个 case
    └── test_user.py            # 16 个 case
```

## 🚀 快速开始

```bash
cd Part2/backend

# 1. 安装依赖（已完成）
pip install -r requirements.txt

# 2. 初始化数据库（建表 + 种子数据）
python -m app.db.init_db

# 3. 启动服务
python run.py
# → Uvicorn running on http://0.0.0.0:8000

# 4. 打开浏览器查看 API 文档
# → http://127.0.0.1:8000/docs
```

## 🧪 测试

```bash
# 跑所有测试（需要禁用冲突的全局插件）
python -m pytest -p no:huace_ai_test_runner

# 跑指定模块
python -m pytest -p no:huace_ai_test_runner tests/test_auth.py -v
python -m pytest -p no:huace_ai_test_runner tests/test_user.py -v
```

测试结果：**29 passed in ~5s**

测试覆盖：
- 登录成功 / 失败（错密码 / 用户不存在 / 缺字段 / 短密码 / 禁用账号）
- 注册成功 / 失败（密码不一致 / 用户名格式 / 重复 / 手机号格式）
- 当前用户（有 token / 无 token / 无效 token）
- 列表（搜索 / 角色筛选 / 状态筛选 / 分页）
- 增 / 删 / 改 / 重置密码 / 启停切换
- admin 账号保护（不可删 / 不可禁）
- 受保护接口需 token
- 角色列表

## 📡 API 端点（与 Part2 前端 `api/*.js` 一一对应）

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/auth/login` | 登录 → `{token, user}` |
| POST | `/api/auth/register` | 注册 → 新 user |
| GET  | `/api/auth/me` | 当前用户（需 Bearer token） |
| GET  | `/api/users` | 用户列表（keyword/role/status/page/pageSize） |
| GET  | `/api/users/roles` | 角色枚举 |
| GET  | `/api/users/{id}` | 用户详情 |
| POST | `/api/users` | 新增 |
| PUT  | `/api/users/{id}` | 编辑（部分字段） |
| DELETE | `/api/users/{id}` | 删除（admin 不可） |
| POST | `/api/users/{id}/reset-password` | 重置密码 |
| POST | `/api/users/{id}/toggle-status` | 启停切换（admin 不可禁） |
| GET  | `/health` | 健康检查 |

### 统一响应格式
```json
{ "ok": true,  "message": "操作成功", "data": {...} }
{ "ok": false, "message": "错误信息", "data": null, "http_code": 400 }
```

## 🔑 默认账号

| 账号 | 密码 | 角色 |
|------|------|------|
| `admin` | `123456` | 超级管理员 |
| `tester1` | `123456` | 测试工程师 |
| `tester2` | `123456` | 测试工程师 |
| `dev1` | `123456` | 开发工程师 |
| `viewer1` | `123456` | 只读用户 |
| `tester3` | `123456` | 测试工程师（已禁用） |

## 🏗️ 架构（与前端一致：模块化 + 零侵入）

- **模块自包含**：每个业务模块（auth、user）有独立的 `router / schemas / service`
- **自动注册**：新模块 = 在 `app/modules/registry.py` 加一行 `MODULES.append({...})`
- **统一响应**：`common/response.py` 的 `ok()` / `fail()` 让所有接口格式一致
- **统一异常**：`core/exceptions.py` 的 `BizException` 由 `error_handler.py` 自动转换为 `{ok:false, message}`
- **配置外部化**：`.env` 改 DB / JWT / 端口，不动代码
- **测试隔离**：每个测试前清表 + 重种 admin，独立无依赖

### 新增模块示例（不改旧代码）
```python
# 1. 新建 app/modules/order/{router.py, schemas.py, service.py}
# 2. app/modules/registry.py 加一行：
#    from app.modules.order.router import router as order_router
#    MODULES.append({"name": "order", "router": order_router})
# 完成！
```

## 🔌 前端对接（可选）

如需让 Part2 前端走真实后端，把 `web/src/api/*.js` 里的 `localStorage` 调用改为 `fetch`：

```js
// api/auth.js 示例
const BASE = 'http://127.0.0.1:8000/api'
export async function login({ username, password }) {
  const r = await fetch(`${BASE}/auth/login`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password })
  })
  const { ok, message, data } = await r.json()
  if (!ok) throw new Error(message)
  return data  // { token, user }
}
```

CORS 已配置允许 `http://localhost:5173` 和 `http://127.0.0.1:5173`。

## ⚠️ 边界

- 不做 Alembic 迁移（演示用 init.sql + create_all 足够）
- 不做异步 SQLAlchemy（同步 + FastAPI 性能足够）
- 不做 RBAC 权限路由（演示阶段所有登录用户能调所有接口）
- 不做限流 / 缓存 / 日志中间件
- 演示项目，JWT 密钥和 DB 密码仅供本地
