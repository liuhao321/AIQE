"""FastAPI 应用入口"""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.common.tool_cli import prepare_tool_path
from app.config import settings
from app.core.docs import setup_local_swagger, setup_swagger_assets
from app.db.ensure_schema import ensure_schema
from app.middleware.cors import add_cors
from app.middleware.error_handler import register_error_handlers
from app.modules.registry import build_api_router


def _prepare_child_env() -> None:
    """让外部 CLI 子进程输出 UTF-8

    平台用**系统 OEM 码页**（cp936）写临时 .cmd —— 这样 cmd 能正确解析
    中文路径参数（否则会被截断，见 chat/workspace.py::_write_shell_script）。
    代价是 cmd 及其子进程默认按 GBK 输出，后端按 UTF-8 解码会让 AI 看到乱码，
    所以给子进程统一设 PYTHONIOENCODING / PYTHONUTF8，输出仍是 UTF-8。
    """
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    os.environ.setdefault("PYTHONUTF8", "1")


def _start_collect_consumer() -> None:
    """启动采集任务消费者（进程内线程）+ 收拾上次没跑完的任务

    **为什么消费者在 API 进程里**：采集任务是单人手工触发的小活，
    不值得为它单独部署一套 RabbitMQ（复杂路由 / 多消费者都用不上）。
    任务放 Redis 队列里持久化，后端重启不丢；
    真要多机并行时，再单独起 app.modules.collect_task.worker。
    """
    from app.modules.collect_task import queue as task_queue

    _recover_interrupted_tasks()
    task_queue.start_consumer()


def _recover_interrupted_tasks() -> None:
    """把上次进程退出时还在跑/排队的任务标成「已中断」

    后端重启时，Redis 队列里的任务会自动被新消费者捡起来继续跑；
    但**已经出队、正在执行**的那些（队列里已经没有它们了）会永远卡在 running。
    这里统一标成 failed，状态里写清楚原因 —— 宁可明确失败，也不要一个永远转圈的假任务。
    """
    import logging

    from app.db.session import SessionLocal
    from app.modules.collect_task import service as task_service

    db = SessionLocal()
    try:
        stale = [t for t in task_service.list_tasks(db, limit=50)
                 if t.get("status") in task_service.RUNNING_STATUSES]
        for t in stale:
            task_service.update_task(
                db, t["id"], status=task_service.STATUS_FAILED,
                message="服务重启，任务已中断（可重新发起）",
            )
        if stale:
            logging.getLogger("app.main").info(
                "[main] 标记了 %d 个中断的采集任务", len(stale)
            )
    except Exception:  # noqa: BLE001
        pass
    finally:
        db.close()


# 模块加载时立即复制 Swagger 资源（避免 mount 时机问题）
setup_swagger_assets()

# 把项目虚拟环境的 Scripts 目录加进 PATH：
# 外部测试工具（aiqe-web-record / aiqe-test-runner ...）都装在项目虚拟环境里，
# 不加的话智能体用 Bash 调它们会「命令找不到」
prepare_tool_path()
_prepare_child_env()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """启动时补建缺失的表（幂等、只建表不动数据）

    首个管理员由初始化命令创建，
    在共享库里跑会冲掉用户数据。详见 app/db/ensure_schema.py。
    """
    ensure_schema()
    _start_collect_consumer()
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
