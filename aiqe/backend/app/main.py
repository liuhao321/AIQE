"""FastAPI 应用入口"""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.common.tool_cli import prepare_tool_path
from app.config import settings
from app.core.docs import setup_local_swagger, setup_swagger_assets
from app.db.ensure_schema import ensure_schema, ensure_default_model_config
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


def _cleanup_stale_mcp_processes() -> None:
    """清掉上一次运行遗留的 MCP server 子进程

    MCP 里凡是 STDIO 形态的都是**有状态**的：每轮对话会 spawn 一份，
    用完要在 finally 里 close。对话被硬断（前端关页面 / 网络断 / 进程被杀）时
    close 不会执行 → 子进程越积越多；新一轮的 agent 还可能连到已经僵死的实例，
    表现为「MCP 浏览器在本轮不可用」。

    后端启动时先扫一遍：本次启动还没建任何 MCP，所以早于本次启动的
    MCP server 进程一定是上一轮遗留的，直接结束掉。
    """
    try:
        import psutil
    except ImportError:
        return
    started_at = psutil.time.time()
    patterns = (
        ("browser_mcp", "server.py"),   # 平台的浏览器 MCP
        (".aiqe", "mcp"),               # 工作空间里的 MCP（db_mcp.py 等）
    )
    killed = 0
    for proc in psutil.process_iter(["pid", "cmdline", "create_time"]):
        try:
            if proc.info["pid"] == os.getpid():
                continue
            cmdline = " ".join(proc.info["cmdline"] or [])
            if not cmdline:
                continue
            if not any(a in cmdline and b in cmdline for a, b in patterns):
                continue
            # 只清比本次启动更早的（本次启动期间新建的不动）
            if (proc.info["create_time"] or 0) >= started_at - 1:
                continue
            proc.terminate()
            killed += 1
        except Exception:  # noqa: BLE001 - 扫不到就跳过
            continue
    if killed:
        import logging

        logging.getLogger("app.main").info(
            "[main] 清理上一轮遗留的 MCP server 进程：%d 个", killed
        )


def _start_collect_consumer() -> None:
    """启动采集任务消费者（进程内线程）+ 收拾上次没跑完的任务

    **为什么消费者在 API 进程里**：采集任务是单人手工触发的小活，
    不值得为它单独部署一套 RabbitMQ（复杂路由 / 多消费者都用不上）。
    任务放 Redis 队列里持久化，后端重启不丢；
    真要多机并行时，再单独起 app.modules.collect_task.worker。
    """
    try:
        from app.modules.collect_task import queue as task_queue
    except ImportError:
        return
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

    为什么不用 `python -m app.db.init_db`：它会清空 users / projects 再重灌种子，
    在共享库里跑会冲掉用户数据。详见 app/db/ensure_schema.py。
    """
    ensure_schema()
    ensure_default_model_config()
    _cleanup_stale_mcp_processes()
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
