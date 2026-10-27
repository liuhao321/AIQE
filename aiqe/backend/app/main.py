"""FastAPI 应用入口"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.config import settings
from app.core.docs import setup_local_swagger, setup_swagger_assets
from app.db.ensure_schema import ensure_schema
from app.middleware.cors import add_cors
from app.middleware.error_handler import register_error_handlers
from app.modules.registry import build_api_router


# 模块加载时立即复制 Swagger 资源（避免 mount 时机问题）
setup_swagger_assets()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """启动时补建缺失的表（幂等、只建表不动数据）

    为什么不用 `python -m app.db.init_db`：它会清空 users / projects 再重灌种子，
    在共享库里跑会冲掉用户数据。详见 app/db/ensure_schema.py。
    """
    ensure_schema()
    yield


def create_app() -> FastAPI:
    # 先不传 docs_url/redoc_url（让默认走 CDN 也不会先初始化）
    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # 跨域
    add_cors(app)

    # 异常处理
    register_error_handlers(app)

    # 业务模块路由
    app.include_router(build_api_router())

    # 自定义 Swagger UI（用本地资源，不用 CDN）
    setup_local_swagger(app)

    # 健康检查
    @app.get("/health")
    def health():
        return JSONResponse({"ok": True, "message": "ok", "data": {"service": settings.APP_NAME}})

    # 根路径
    @app.get("/")
    def root():
        return JSONResponse({
            "ok": True,
            "message": f"Welcome to {settings.APP_NAME}",
            "data": {"docs": "/docs"},
        })

    return app


app = create_app()
