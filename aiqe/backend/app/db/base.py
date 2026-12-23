"""SQLAlchemy 2.0 声明式基类"""
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """所有 ORM model 继承此基类"""
    pass
