"""CORS 中间件（从 settings 读取允许的 origin）"""
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings


def add_cors(app) -> None:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
