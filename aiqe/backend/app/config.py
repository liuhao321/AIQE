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
    # 模型调用失败时的重试次数（0 = 不重试）。
    # 默认 1（最多 2 次尝试）—— 3 次重试 + SDK 自己的重试会叠乘成 12 次请求，
    # 模型不可用时用户要等 8 秒才看到报错。
    AI_MODEL_MAX_RETRIES: int = 1
    # 两次重试之间的间隔（秒）
    AI_MODEL_RETRY_DELAY: float = 1.0
    # 单次模型请求的超时（秒）—— 网关挂住时不要无限等
    AI_MODEL_TIMEOUT: float = 60.0

    # ===== AI 智能体 =====
    # 是否允许 Agent 用 Bash 跑脚本。
    #
    # 默认**打开**：平台的定位就是让智能体驱动本机的测试工具链
    #（huace-web-record / huace-mitmproxy-record / huace-api-cli / inspect_recording.py ...），
    # 关掉的话技能里的命令行步骤一步都跑不了，智能体只能让你自己去终端敲。
    #
    # ⚠️ Bash 不是操作系统级沙箱 —— 它跑的是服务器上的真实进程、继承运行账号的全部权限。
    # 平台仍然拦得住这些（见 chat/workspace.py::ProjectBackend._guard_command
    # 与 AgentScope 自带的安全检查）：
    #   - 危险命令模式：rm -rf / dd / mkfs / format / chmod 777 / kill -9 ...
    #   - 敏感路径：.ssh / .git / .env / .bashrc 等
    #   - 命令替换等注入结构：$(...) / <(...) / 反引号
    #   - 越出项目工作空间的路径：`..` 与外部绝对路径
    AI_ENABLE_BASH_TOOL: bool = True
    AI_AGENT_NAME: str = "AIQE-Assistant"
    AI_AGENT_SYSTEM_PROMPT: str = (
        "你是 AIQE 测试平台的 AI 助手，"
        "擅长软件测试领域的问题解答，"
        "包括测试用例设计、测试流程梳理、自动化测试脚本与测试报告分析。"
        "请用简洁、专业的中文回答用户的问题。"
    )
    # 对话回复语言。
    # **必须在这里单独配**：选了智能体之后，智能体自己的提示词会整个替换掉
    # AI_AGENT_SYSTEM_PROMPT（见 chat/service.py::prepare_run），
    # 所以「用中文回答」这条只能由平台自己追加，否则一选智能体就丢了。
    # 留空 = 不强制，由智能体自己的提示词决定。
    AI_REPLY_LANGUAGE: str = "简体中文"

    # ===== 抓包录制（huace-mitmproxy-record）=====
    # 总开关：关掉就不给智能体挂录制工具，HTTP 接口也拒绝启动。
    # 录制会拉起真实进程，首次运行还可能装系统 CA 证书（要管理员权限），所以默认关。
    AI_RECORD_ENABLED: bool = False
    # mitmproxy 代理端口（客户端指向这里）
    AI_RECORD_PROXY_PORT: int = 8080
    # mitmweb Web UI 端口（原始入口）
    AI_RECORD_WEB_PORT: int = 8081
    # 控制面板端口（含「停止录制」按钮）
    AI_RECORD_CONTROL_PORT: int = 9090
    # 输出根目录名（相对于项目工作空间）
    AI_RECORD_OUTPUT_DIRNAME: str = "AI-信息采集"
    # 启动：等待控制面板就绪的最长秒数
    AI_RECORD_STARTUP_TIMEOUT: float = 60.0
    # 停止：等待 CLI 退出的最长秒数
    AI_RECORD_STOP_TIMEOUT: float = 30.0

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
