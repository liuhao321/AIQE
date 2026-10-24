"""应用配置（pydantic-settings，从 .env 加载）"""
import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # 服务
    APP_NAME: str = "AIQE-Part2-Backend"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    DEBUG: bool = True

    # 工作空间根目录（默认 ~/.huace_data/workspace，可用 .env 覆盖）
    WORKSPACE_ROOT: str = "~/.huace_data/workspace"

    # 安全
    JWT_SECRET: str = "change-me"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 720

    # 数据库
    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = ""
    DB_NAME: str = "aiqe_project"

    # CORS
    CORS_ORIGINS: str = "*"

    @property
    def DATABASE_URL(self) -> str:
        return (
            f"mysql+pymysql://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}?charset=utf8mb4"
        )

    @property
    def cors_origins_list(self) -> list[str]:
        if self.CORS_ORIGINS.strip() == "*":
            return ["*"]
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def workspace_root_path(self) -> Path:
        """解析后的工作空间根目录（~ 已展开，绝对路径）"""
        return Path(os.path.expanduser(self.WORKSPACE_ROOT)).resolve()


settings = Settings()
