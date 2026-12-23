# 参与贡献

先阅读[安装指南](docs/setup.md)和[隐私说明](PRIVACY.md)。从 main 新建分支，保持一次修改聚焦一个问题。提交说明包含复现步骤、结果与测试范围，界面截图只用虚构数据。安全问题请[私下报告](SECURITY.md)。

## 本地检查

在仓库根目录执行。后端测试会创建按进程区分的测试库并清空测试表，必须使用独立、可丢弃的 MySQL 实例，测试用户需要有创建测试库的权限。用 DB_HOST、DB_PORT、DB_USER、DB_PASSWORD 环境变量指定该实例。运行结束后检查并清理测试库。

```powershell
python scripts/check_public.py
cd aiqe/web
npm ci
node --test tests/navigation.test.mjs
npm run build
cd ../backend
python -m pytest tests/test_open_init.py tests/test_auth.py
```

提交前使用 git diff --cached 审查全部变更。自动检查只能发现部分敏感信息。运行数据、第三方课程和内部文档不得随源码提交。贡献按仓库 MIT 许可发布，请确认拥有所提交内容的授权。
