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

    # ===== AI 模型（AgentScope）=====
    # 模型 API：openai(兼容) / dashscope / anthropic / deepseek / moonshot
    #          / minimax / gemini / volcengine / xai / ollama
    AI_MODEL_PROVIDER: str = "openai"
    AI_MODEL_API_KEY: str = ""
    AI_MODEL_BASE_URL: str = ""      # 留空 = 用该 API 的官方地址（OpenAI 兼容一般要带 /v1）
    AI_MODEL_NAME: str = "gpt-4o-mini"
    AI_MODEL_CONTEXT_SIZE: int = 128000
    AI_MODEL_MAX_TOKENS: int = 2048
    AI_MODEL_TEMPERATURE: float = 0.7

    # ===== AI 智能体 =====
    # 是否允许 Agent 用 Bash 跑脚本。Bash 不是操作系统级沙箱，
    # 开了等于让模型在服务器上跑真实进程（继承运行账号权限），默认关闭。
    AI_ENABLE_BASH_TOOL: bool = False
    AI_AGENT_NAME: str = "AIQE-Assistant"
    AI_AGENT_SYSTEM_PROMPT: str = (
        "你是 AIQE 测试平台的 AI 助手，"
        "擅长软件测试领域的问题解答，"
        "包括测试用例设计、测试流程梳理、自动化测试脚本与测试报告分析。"
        "请用简洁、专业的中文回答用户的问题。"
    )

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
