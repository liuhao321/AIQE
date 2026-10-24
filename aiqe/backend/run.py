"""启动入口：python run.py

日志：写入 backend/log/<YYYY-MM-DD_HHMMSS>.txt（含 uvicorn 访问日志 + 业务日志）
"""
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

# 切到 run.py 所在目录，保证 .env 相对路径正确
HERE = Path(__file__).resolve().parent
os.chdir(HERE)
# 把 backend 加入 path（使 `app.*` 可导入）
sys.path.insert(0, str(HERE))

import uvicorn
from app.config import settings

# 日志目录：Part2/backend/log/
LOG_DIR = HERE / "log"
LOG_DIR.mkdir(parents=True, exist_ok=True)

# 文件名：2026-10-09_143012.txt
LOG_FILE = LOG_DIR / f"{datetime.now().strftime('%Y-%m-%d_%H%M%S')}.txt"


def _build_logging_config():
    """构造 logging 配置：控制台 + 文件双输出"""
    fmt = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
    formatter = logging.Formatter(fmt, datefmt="%Y-%m-%d %H:%M:%S")
    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    file_handler.setFormatter(formatter)
    file_handler.setLevel(logging.INFO)
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {"default": {"format": fmt, "datefmt": "%Y-%m-%d %H:%M:%S"}},
        "handlers": {
            "default": {"class": "logging.StreamHandler", "stream": sys.stdout, "formatter": "default"},
            "file": {"class": "logging.FileHandler", "filename": str(LOG_FILE), "formatter": "default", "encoding": "utf-8"},
        },
        "loggers": {
            "uvicorn": {"handlers": ["default", "file"], "level": "INFO", "propagate": False},
            "uvicorn.error": {"handlers": ["default", "file"], "level": "INFO", "propagate": False},
            "uvicorn.access": {"handlers": ["default", "file"], "level": "INFO", "propagate": False},
        },
        "root": {"handlers": ["default", "file"], "level": "INFO"},
    }


if __name__ == "__main__":
    print(f"[run] log file: {LOG_FILE}")
    # reload 模式在 nohup/管道下会因 stdout 不能 pickle 而失败
    # 用环境变量 AIQE_RELOAD=1 显式开启（仅交互式终端使用）
    import os
    use_reload = os.environ.get("AIQE_RELOAD") == "1"
    uvicorn.run(
        "app.main:app",
        host=settings.APP_HOST,
        port=settings.APP_PORT,
        reload=use_reload,
        log_level="info",
        log_config=_build_logging_config(),
    )
