"""Initialize an empty database without resetting existing users or projects."""
import time
from getpass import getpass
from sqlalchemy import text
from app.core.security import hash_password
from app.db.ensure_schema import ensure_schema
from app.db.session import SessionLocal


def main():
    ensure_schema()
    with SessionLocal() as db:
        if db.scalar(text("SELECT COUNT(*) FROM users")):
            print("已有用户，跳过初始化。")
            return
        password = getpass("设置 admin 密码（12–30 个字符，不回显）")
        if not 12 <= len(password) <= 30 or len(password.encode()) > 72 or password != password.strip():
            raise SystemExit("请使用 12–30 个字符，最多 72 字节，不含首尾空格。")
        if password != getpass("确认密码"):
            raise SystemExit("两次密码不一致。")
        db.execute(text("""INSERT INTO users (id,username,password_hash,name,phone,role,status,created_at)
            VALUES ('u001','admin',:pwd,'管理员','','超级管理员','enabled',:ts)"""),
            {"pwd":hash_password(password),"ts":int(time.time()*1000)})
        db.commit()
        print("admin 已创建，请登录并新建项目。")


if __name__ == "__main__":
    main()
