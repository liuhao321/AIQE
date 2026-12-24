# 首次安装

## 环境怎么准备

平台只需要一套代码环境。仓库根目录的 .venv 供后端和五个测试工具共用，aiqe/web/node_modules 供前端使用。前端和后端需要分别启动两个进程，所以通常会打开两个终端，这不代表要维护两份代码。

MySQL 是结构化数据的基础依赖。Redis、RabbitMQ、MinIO 是可选组件，平台在未配置时会对部分异步、队列和对象存储能力降级。生产部署时可以把前端、后端和中间件放在不同机器或容器中，但仍然使用同一份代码版本和同一套配置约定。

以下命令使用 Windows PowerShell。用普通用户在独立目录安装。建议先用本机 MySQL 8 和虚构数据验证。

## 1. 准备数据库

在 MySQL 管理会话执行下列语句。先把密码占位符替换成新生成的独立密码。已有同名数据库或用户时请先检查用途，不要复用业务库。

```sql
CREATE DATABASE aiqe_project CHARACTER SET utf8mb4;
CREATE USER 'aiqe'@'127.0.0.1' IDENTIFIED BY '<替换为随机密码>';
GRANT ALL PRIVILEGES ON aiqe_project.* TO 'aiqe'@'127.0.0.1';
```

## 2. 安装平台和执行工具

```powershell
git clone https://github.com/liuhao321/AIQE.git
cd AIQE
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r aiqe/backend/requirements.txt
python -m pip install -e ./.tools/pkgs/aiqe-web-record -e ./.tools/pkgs/aiqe-web-cli -e ./.tools/pkgs/aiqe-api-cli -e ./.tools/pkgs/aiqe-test-runner
python -m playwright install chromium
cd aiqe/backend
python bootstrap.py
python -m app.db.init_db
python run.py
```

bootstrap.py 提示输入数据库密码，创建本地 .env 并生成独立 JWT_SECRET。已有 .env 会保留。自定义主机、端口和库名时，在初始化之前修改 DB_HOST、DB_PORT、DB_NAME 和 DB_USER。检查环境变量是否覆盖了这些设置。

初始化会检查表结构，仅在用户表为空时创建 admin。设置 12–30 个字符、最多 72 字节的密码。重复运行不会重置密码。升级前先备份数据库和工作空间，不要手工执行整份 init_db.sql。

访问 [健康检查](http://127.0.0.1:8000/health) 和 [接口文档](http://127.0.0.1:8000/docs)。后续启动只需激活环境，在 aiqe/backend 执行 python run.py。

## 3. 启动前端

在仓库根目录打开第二个终端。

```powershell
cd aiqe/web
npm ci
npm run dev
```

打开 [本地平台](http://127.0.0.1:5173)，使用 admin 和刚设置的密码登录。新建项目并设为个人默认项目，创建环境，在需求列表中新增一条示例需求，刷新确认已保存。两个终端分别按 Ctrl+C 停止服务。

## 可选配置

- 在模型中心填写模型服务、模型名和密钥。首次评审使用虚构数据，有原型图时选择支持图片的模型。
- Redis 使用 REDIS_URL，RabbitMQ 使用 RABBITMQ_URL，MinIO 使用 MINIO_ENDPOINT、MINIO_ACCESS_KEY、MINIO_SECRET_KEY 和 MINIO_BUCKET。远程对象存储配置 MINIO_SECURE=true。修改后重启后端。
- 默认由管理员创建账号。可信环境需要开放注册时，在后端 .env 设置 ALLOW_REGISTRATION=true，在 aiqe/web/.env.local 设置 VITE_ALLOW_REGISTRATION=true，重启两端。
- 代理录制可在仓库根目录单独执行 `py -3.11 -m venv .tools/mitmproxy-venv`，再执行 `.\.tools\mitmproxy-venv\Scripts\python.exe -m pip install -e ./.tools/pkgs/aiqe-mitmproxy-record`。参阅[工具说明](../.tools/pkgs/aiqe-mitmproxy-record/README.md)，使用独立测试浏览器并在结束后还原代理和证书设置。

## 排查

- 无法连接数据库时确认 MySQL 正在运行、账号授权的主机和 DB_HOST 一致、密码正确。不要公开 .env。
- 前端接口失败时先检查 /health。后端端口更改后，启动前端前设置 VITE_API_TARGET 指向新地址。前端端口变更时同步更新后端 CORS_ORIGINS。
- SNAP 没有窗口时检查浏览器安装、桌面会话和有头模式。在远程服务器上启动的浏览器窗口会显示在远端桌面。

