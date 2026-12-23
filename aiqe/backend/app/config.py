"""应用配置（pydantic-settings，从 .env 加载）"""
import os
from pathlib import Path

from pydantic import Field
from urllib.parse import quote
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # 服务
    APP_NAME: str = "AIQE-Backend"
    APP_HOST: str = "127.0.0.1"
    APP_PORT: int = 8000
    DEBUG: bool = False

    # 相对路径固定以 aiqe 目录为基准，支持部署时指定统一挂载点。
    WORKSPACE_ROOT: str = "workspace"

    # 安全
    JWT_SECRET: str = Field(min_length=32)
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 720

    # 数据库
    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 3306
    DB_USER: str = "aiqe"
    DB_PASSWORD: str = ""
    DB_NAME: str = Field("aiqe_project", pattern=r"^[A-Za-z0-9_]{1,64}$")

    # CORS
    CORS_ORIGINS: str = "http://127.0.0.1:5173,http://localhost:5173"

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
    #（界面录制 / 抓包录制 / 接口 CLI / inspect_recording.py ...，命令名见下方 TOOL_* 配置），
    # 关掉的话技能里的命令行步骤一步都跑不了，智能体只能让你自己去终端敲。
    #
    # ⚠️ Bash 不是操作系统级沙箱 —— 它跑的是服务器上的真实进程、继承运行账号的全部权限。
    # 平台仍然拦得住这些（见 chat/workspace.py::ProjectBackend._guard_command
    # 与 AgentScope 自带的安全检查）：
    #   - 危险命令模式：rm -rf / dd / mkfs / format / chmod 777 / kill -9 ...
    #   - 敏感路径：.ssh / .git / .env / .bashrc 等
    #   - 命令替换等注入结构：$(...) / <(...) / 反引号
    #   - 越出项目工作空间的路径：`..` 与外部绝对路径
    ALLOW_REGISTRATION: bool = False
    AI_ENABLE_BASH_TOOL: bool = False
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

    # ===== 基础设施（Redis / RabbitMQ / MinIO）=====
    # 三个都是**可选**的：连不上时平台照常工作，只是没有队列 / 对象存储
    # （任务退回到进程内跑，产物只落本地）。
    REDIS_URL: str = ""
    REDIS_PASSWORD: str = ""
    RABBITMQ_URL: str = ""
    # 任务队列（Redis List）：轻量、持久化、后端重启不丢
    REDIS_TASK_QUEUE: str = "aiqe:queue:collect"
    # RabbitMQ 队列：**留给真正需要复杂消息中间件的业务**（测试计划并行执行），
    # 采集任务默认不走它（选型说明见 app/common/infra.py）
    COLLECT_QUEUE: str = "aiqe.collect"
    COLLECT_DLQ: str = "aiqe.collect.dlq"
    # RabbitMQ 队列：测试计划执行（一次 run 一条消息，可被多机 worker 消费）
    # 主队列 = 执行任务；死信队列 = 执行失败 / 执行异常的消息，供人工捞起重跑
    PLAN_RUN_QUEUE: str = "aiqe.plan.run"
    PLAN_RUN_DLQ: str = "aiqe.plan.run.dlq"
    MINIO_ENDPOINT: str = "127.0.0.1:9000"
    MINIO_ACCESS_KEY: str = ""
    MINIO_SECRET_KEY: str = ""
    MINIO_BUCKET: str = "aiqe-artifacts"
    MINIO_SECURE: bool = False

    # ===== 外部测试工具链（可执行命令名）=====
    # 平台调的是本机单独安装的测试工具（界面录制 / 抓包录制 / 接口 CLI / 自动化执行器）。
    # 这里写的是**候选名**（逗号分隔，按顺序探测）：
    #   - 装了哪个名字就用哪个；都没装 → 用第一个名字写进提示词
    # 工具重装/换名后，这里（或 .env）同步改即可。
    TOOL_WEB_RECORD_CMD: str = "aiqe-web-record"
    TOOL_MITMPROXY_RECORD_CMD: str = "aiqe-mitmproxy-record"
    TOOL_API_CLI_CMD: str = "aiqe-api-cli"
    TOOL_WEB_CLI_CMD: str = "aiqe-web-cli"
    TOOL_ANDROID_CLI_CMD: str = "aiqe-android-cli"
    TOOL_TEST_RUNNER_CMD: str = "aiqe-test-runner"
    # 抓包录制 CLI 的 python 模块名（找不到可执行文件时的回退入口）
    TOOL_MITMPROXY_RECORD_MODULE: str = "aiqe_mitmproxy_record"
    # 抓包录制技能在项目工作空间里的目录名（.aiqe/skills/<name>）
    TOOL_MITMPROXY_RECORD_SKILL: str = "aiqe-mitmproxy-record"
    # 额外的工具搜索目录（相对仓库根，逗号分隔）——
    # 当前解释器所在的项目虚拟环境目录会自动加入，这里是补充。
    # 抓包录制工具依赖 mitmproxy 11（上游硬 pin h11<=0.14 / cryptography<44.1），
    # 与后端依赖（httpx → httpcore → h11>=0.16）冲突，所以它单独装在
    # .tools/mitmproxy-venv 里，启动时把它的 Scripts 目录加进 PATH。
    TOOL_SEARCH_DIRS: str = ".tools/mitmproxy-venv/Scripts"

    # ===== 抓包录制（mitmproxy-record CLI）=====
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
            f"mysql+pymysql://{quote(self.DB_USER, safe='')}:{quote(self.DB_PASSWORD, safe='')}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}?charset=utf8mb4"
        )

    @property
    def cors_origins_list(self) -> list[str]:
        if self.CORS_ORIGINS.strip() == "*":
            return ["*"]
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def workspace_root_path(self) -> Path:
        root = Path(os.path.expanduser(self.WORKSPACE_ROOT))
        return (Path(__file__).resolve().parents[2] / root).resolve()


settings = Settings()
