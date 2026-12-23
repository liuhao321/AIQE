"""Create local settings without overwriting an existing environment."""
import json
import os
import secrets
from getpass import getpass
from pathlib import Path

root = Path(__file__).resolve().parent
target = root / ".env"
if target.exists():
    raise SystemExit(".env 已存在，未修改。请检查配置后运行 python -m app.db.init_db")
secret = secrets.token_urlsafe(48)
password = getpass("请输入 MySQL 用户 aiqe 的密码（不回显）")
if not password:
    raise SystemExit("未提供密码，未写入文件。")
settings = (root / ".env.example").read_text(encoding="utf-8")
settings = settings.replace("JWT_SECRET=\n", f"JWT_SECRET={secret}\n")
settings = settings.replace("DB_PASSWORD=\n", "DB_PASSWORD=" + json.dumps(password, ensure_ascii=False) + "\n")
with os.fdopen(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w", encoding="utf-8") as f:
    f.write(settings)
print("已生成 .env。核对数据库配置后运行 python -m app.db.init_db")
