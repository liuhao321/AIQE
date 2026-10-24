# Part2 Backend 后端开发规范

> FastAPI + SQLAlchemy 2.0 + MySQL。所有后端代码必须遵守本规范。

## 1. 技术栈

| 用途 | 选型 |
|------|------|
| Web 框架 | FastAPI 0.141+ |
| ASGI 服务器 | Uvicorn（带 `reload`）|
| ORM | SQLAlchemy 2.0（**同步**）+ PyMySQL |
| 密码 | `bcrypt` 4.x（直接调用，不用 passlib）|
| JWT | `python-jose`（HS256）|
| 校验 | Pydantic 2.9+ |
| 配置 | pydantic-settings（从 `.env` 读取）|
| 测试 | pytest + `fastapi.testclient.TestClient` |
| DB 初始化 | `init.sql` + `Base.metadata.create_all()` + 启动种子脚本 |

## 2. 目录结构

```
backend/
├── .env / .env.example      # 本地配置（不入版本库）
├── requirements.txt         # 依赖锁版本
├── pytest.ini               # pytest 配置
├── init_db.sql              # 建表 SQL（执行 init_db.py 时自动跑）
├── run.py                   # 启动入口
├── README.md
│
├── app/
│   ├── main.py              # FastAPI app 入口 + 异常处理
│   ├── config.py            # Settings 类（pydantic-settings）
│   │
│   ├── core/                # 跨切面
│   │   ├── security.py      # hash_password / verify_password / JWT
│   │   ├── deps.py          # get_db / get_current_user（FastAPI Depends）
│   │   ├── exceptions.py    # BizException / Unauthorized / Forbidden / NotFound / Conflict
│   │   └── docs.py          # 本地化 Swagger UI 资源
│   │
│   ├── common/              # 通用工具
│   │   ├── response.py      # ok() / fail()
│   │   └── pagination.py    # Pagination 类
│   │
│   ├── db/                  # 数据库
│   │   ├── base.py          # DeclarativeBase
│   │   ├── session.py       # engine + SessionLocal + get_db
│   │   └── init_db.py       # 建表 + 种子数据
│   │
│   ├── middleware/          # 中间件
│   │   ├── cors.py          # CORS 配置
│   │   └── error_handler.py # BizException → {ok:false, message}
│   │
│   └── modules/             # 业务模块（自包含 + 自动注册）
│       ├── registry.py      # 模块聚合
│       ├── auth/            # 认证（router/schemas/service）
│       └── user/            # 用户管理
│
└── tests/
    ├── conftest.py          # 客户端 + 清理 fixtures
    ├── test_auth.py
    └── test_user.py
```

## 3. 命名规范

| 类型 | 规范 | 示例 |
|------|------|------|
| Python 文件 / 目录 | snake_case | `user_service.py` |
| 类 | PascalCase | `class UserCreate(BaseModel)` |
| 函数 / 变量 | snake_case | `def get_user_by_id(...)` |
| 常量 | UPPER_SNAKE | `PLAIN_PASSWORD = "123456"` |
| 路由路径 | kebab-case | `/api/reset-password` |
| 数据库表 | snake_case 复数 | `users` |
| 数据库字段 | snake_case | `created_at`, `password_hash` |
| 模块名 | 单词 | `auth`, `user` |

## 4. 模块化"零侵入"原则（与前端对齐）

```
新功能 = 新建 app/modules/<feature>/ 目录 + 在 registry.py 注册
```

**禁止**：
- ❌ 在已有模块加新接口
- ❌ 修改 `core/` / `common/` / `db/` 现有文件来适配新功能（除非跨切面改动）
- ❌ 把多个不相关业务塞进同一模块

**必须**：
- ✅ 每个模块的 `router.py` 导出 `APIRouter(prefix='/feature')`
- ✅ `schemas.py` 放 Pydantic 模型（请求/响应）
- ✅ `service.py` 放业务逻辑（被 router 调用）
- ✅ 在 `registry.py` 的 `MODULES` 数组加一行

### 模块文件模板
```python
# app/modules/<feature>/router.py
router = APIRouter(prefix="/feature", tags=["feature"])

@router.get("")
def list_items(db: Session = Depends(get_db)):
    return ok(service.list_items(db))

# app/modules/registry.py
from app.modules.feature.router import router as feature_router
MODULES = [
    {"name": "auth", "router": auth_router},
    {"name": "feature", "router": feature_router},  # ← 加这一行
]
```

## 5. API 设计规范

### 路径
- 统一前缀 `/api/`
- 资源用复数：`/users`, `/roles`
- 子资源：`/users/{id}/reset-password`

### 方法语义
| 方法 | 用途 | 是否幂等 |
|------|------|----------|
| GET | 查询 | 是 |
| POST | 创建 / 触发动作 | 否 |
| PUT | 全量更新 | 是 |
| DELETE | 删除 | 是 |
| PATCH | 部分更新（暂未用） | - |

### 请求/响应
```python
# 请求
class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=20, pattern=r"^[a-zA-Z0-9_]+$")
    password: str = Field(..., min_length=6, max_length=30)
    # ...

# 响应（统一用 common.response.ok / fail）
@router.post("")
def create_user(req: UserCreate, db: Session = Depends(get_db)):
    user = service.add_user(db, req.model_dump())
    return ok(user.model_dump(), message="创建成功")
```

### 统一响应格式（与前端约定）
```json
{ "ok": true,  "message": "操作成功", "data": {...} }
{ "ok": false, "message": "错误信息", "data": null }
```

### 异常
**永远抛 `BizException` 或其子类**，不要直接 return `fail()`：
```python
# ✅ 正确
if not exists: raise NotFound("用户不存在")
raise BizException("操作失败", code=400)

# ❌ 禁止
if not exists: return fail("用户不存在")
```

`error_handler.py` 自动捕获并转换为 `{ok:false, message}` 响应。

## 6. 数据库规范

### 表设计
- 表名 `snake_case` 复数（`users`）
- 主键 `VARCHAR(32)`（如 `u001`，或时间戳生成的 ID）
- 时间戳用 `BIGINT` 存**毫秒**（与前端约定一致）
- 状态字段用字符串（`enabled` / `disabled`）而非数字

### 查询用 SQLAlchemy 2.0 + raw SQL（暂）
```python
from sqlalchemy import text

def get_user_by_username(db: Session, username: str) -> dict | None:
    row = db.execute(
        text("SELECT id, username, name, role, status, created_at "
             "FROM users WHERE username = :u"),
        {"u": username},
    ).first()
    return dict(row._mapping) if row else None
```

理由：避免 ORM model 定义 + 表结构变更时改 model；保持 service 层薄。

## 7. 安全规范

### 密码
- 永远存 `bcrypt hash`，**绝不明文**
- 用 `app/core/security.py` 的 `hash_password` / `verify_password`
- 登录失败统一返回 "账号或密码错误"（不区分用户名是否存在）

### JWT
- 签发：`create_access_token({"sub": user.id, "username": ...})`
- 验证：`get_current_user` 依赖从 `Authorization: Bearer <token>` 解析
- 过期：默认 720 分钟（12h），可在 `.env` 的 `JWT_EXPIRE_MINUTES` 调整

### 输入校验
- 所有 API 入参必须经过 Pydantic 校验
- 字符串长度、pattern、必填项都要在 `Field(...)` 声明
- 业务校验失败抛 `BizException`（HTTP 200 + `{ok:false}`）

## 8. 错误处理

### HTTP 状态码
- 200：业务成功
- 200 + `{ok:false}`：业务失败（如密码错误）
- 400：参数错误（Pydantic 422 自动）
- 401：未登录或 token 失效
- 403：无权限（如 admin 保护）
- 404：资源不存在
- 409：冲突（如重复）

### 异常到响应的转换
`app/middleware/error_handler.py` 自动处理：
- `BizException` → `{ok:false, message, http_code}`
- `RequestValidationError` (Pydantic) → `{ok:false, message: "字段: 错误", http_code:422}`
- `Exception` (兜底) → `{ok:false, message: "服务器内部错误", http_code:500}`

## 9. 测试规范

### 文件组织
- `tests/conftest.py`：fixtures（client / admin_user / auth_header / reset_and_seed_admin）
- `tests/test_<module>.py`：每个模块一个测试文件

### 编写原则
- **每个测试独立**：autouse fixture 清表 + 重新 seed admin
- **业务方法**：直接调 service（不经过 HTTP），跑得快
- **接口方法**：用 `client` fixture 测 HTTP 状态码 + body
- **断言风格**：用 pytest assert + 直接比较 `r.json()['ok']` 等字段

### 运行
```bash
# 跑全部
python -m pytest -p no:huace_ai_test_runner

# 跑指定
python -m pytest -p no:huace_ai_test_runner tests/test_auth.py -v
```

## 10. 配置规范

- 所有配置走 `app/config.py` 的 `Settings` 类（pydantic-settings）
- `.env` 文件不提交（已加入 `.gitignore`）
- 敏感信息（DB 密码、JWT 密钥）只在 `.env`，不在代码里硬编码
- 配置项统一用大写 + 下划线（`DB_HOST`、`JWT_SECRET`）

## 11. 启动

```bash
# 安装依赖
pip install -r requirements.txt

# 初始化 DB（建表 + 种子数据）
python -m app.db.init_db

# 启动（端口在 .env 的 APP_PORT）
python run.py          # 默认 0.0.0.0:8000
# → API 文档：http://127.0.0.1:8000/docs

# 运行测试
python -m pytest -p no:huace_ai_test_runner -v
```

## 12. 禁列表

- ❌ 用 `passlib` 包装 bcrypt（与 bcrypt 4.x 不兼容）
- ❌ 异步 SQLAlchemy（演示阶段不需要）
- ❌ Alembic 迁移（init.sql + create_all 足够）
- ❌ 在 service 里直接返回 `dict`（必须返回 Pydantic 模型或明确定义的 dict）
- ❌ 暴露 `password_hash` 到响应
- ❌ 在 router 里写业务逻辑（放 service）
- ❌ 用全局变量保存用户态（用 Depends）
- ❌ 把 `request.json` 直接当字典用（用 Pydantic 校验）
- ❌ 写注释掉的代码（用 git 找回）

## 13. 性能

- DB 查询尽量命中索引（username/status/role 都已加）
- 列表分页默认 10/页，最大 200（Pagination 校验）
- 不在响应中返回不需要的字段（如 password_hash）
- 用 `exclude` / `exclude_unset` 控制 Pydantic 输出

## 14. 检查清单（提交前）

- [ ] 新模块仅在 `app/modules/<feature>/` 加文件
- [ ] 在 `registry.py` 的 `MODULES` 数组注册
- [ ] 路由用 `BizException` / `NotFound` 等异常，不直接 `return fail()`
- [ ] 入参用 Pydantic 校验（Field 声明 min_length / pattern）
- [ ] 响应不暴露 `password_hash`
- [ ] 业务错误信息明确（如"账号已存在"而非"错误"）
- [ ] pytest 全绿（`python -m pytest -p no:huace_ai_test_runner`）
- [ ] curl 测试主要接口通过
- [ ] Swagger UI（`/docs`）能正常打开
