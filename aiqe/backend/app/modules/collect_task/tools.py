"""给智能体的后台采集任务工具

三个工具：

- **StartCollectTask**：把一批 URL 丢进后台采集，主对话立刻拿到 task_id，
  不被长任务占住。
- **ListCollectTasks**：看任务状态（AI 下一轮就能回答「采完了吗」）。
- **StopCollectTask**：终止任务。

权限写死 ALLOW —— 引擎看到 ALLOW 直接放行（平台没有确认 UI，
触发等待确认就是挂死会话）。真正的闸门在**采集执行器**里：
没有用户在 SNAP 面板点过「授权 AI 采集」，任务直接失败并带回授权提示。
"""
from __future__ import annotations

import logging

from agentscope.permission import PermissionBehavior, PermissionDecision
from agentscope.tool import FunctionTool

from app.db.session import SessionLocal
from app.modules.collect_task import queue as task_queue
from app.modules.collect_task import service as task_service

logger = logging.getLogger("app.collect_task.tools")

_ALLOW = PermissionDecision(
    behavior=PermissionBehavior.ALLOW,
    message="后台采集任务由平台托管，自动放行。",
)

_START_SCHEMA = {
    "type": "object",
    "properties": {
        "urls": {
            "type": "array",
            "items": {"type": "string"},
            "description": "要采集的页面 URL 列表（完整地址，含协议）。",
        },
        "module": {
            "type": "string",
            "description": "模块名（会作为一级目录，如「报表」「档案」）。",
        },
        "base_url": {
            "type": "string",
            "description": "站点根地址（如 https://app.example.com），可留空。",
        },
    },
    "required": ["urls"],
}

_LIST_SCHEMA = {
    "type": "object",
    "properties": {
        "limit": {
            "type": "integer",
            "description": "最多返回多少条任务（默认 5）。",
        },
    },
    "required": [],
}

_STOP_SCHEMA = {
    "type": "object",
    "properties": {
        "task_id": {
            "type": "string",
            "description": "要终止的任务 id。",
        },
    },
    "required": ["task_id"],
}


def build_tools(
    workspace_path: str,
    project_id: str = "",
    user_id: str = "",
    agent_id: str = "",
    session_id: str = "",
) -> list:
    """构造后台采集工具（挂给智能体）"""
    if not project_id:
        return []

    def start_collect_task(
        urls: list[str] | None = None,
        module: str = "",
        base_url: str = "",
    ) -> str:
        """把一批页面丢进**后台**采集任务。

        适合「一次要采很多页面」的场景：任务在后台跑，主对话不会被占住，
        你可以继续聊别的；想看进度就调 ListCollectTasks。

        注意：采集需要用户先在浏览器 SNAP 面板点过「授权 AI 采集」，
        没授权时任务会直接失败并带回授权提示 —— 把它转达给用户即可。

        Args:
            urls (list[str]): 要采集的页面地址列表。
            module (str): 模块名（作为一级目录）。
            base_url (str): 站点根地址，可留空。
        """
        url_list = [u.strip() for u in (urls or []) if u and u.strip()]
        if not url_list:
            return "采集失败：urls 不能为空，请给出要采集的页面地址列表。"
        db = SessionLocal()
        try:
            task = task_service.create_task(
                db,
                project_id=project_id,
                user_id=user_id,
                agent_id=agent_id,
                session_id=session_id,
                base_url=base_url,
                module_name=module or "采集",
                urls=url_list,
            )
        finally:
            db.close()
        task_id = task["id"]
        how = task_queue.dispatch(task_id)
        return (
            f"后台采集任务已创建。\n"
            f"- 任务 id：{task_id}\n"
            f"- 页面数：{len(url_list)}\n"
            f"- 模块：{module or '采集'}\n"
            f"- 执行方式：{'队列 worker' if how == 'queued' else '进程内'}\n"
            f"- 产物目录：AI-信息采集/{module or '采集'}/\n"
            "任务在后台跑，主对话可以继续。问「采完了吗」时调用 ListCollectTasks 查状态。"
        )

    def list_collect_tasks(limit: int = 5) -> str:
        """查看后台采集任务的状态（最近几条）。

        Args:
            limit (int): 最多返回多少条。
        """
        db = SessionLocal()
        try:
            tasks = task_service.list_tasks(db, project_id=project_id, limit=limit)
        finally:
            db.close()
        if not tasks:
            return "当前没有后台采集任务。"
        lines = ["后台采集任务："]
        for t in tasks:
            lines.append(
                f"- {t['id']} | {t['status']} | {t['progress']}/{t['total']} | "
                f"{t.get('module_name') or ''} | {t.get('message') or ''}"
            )
        return "\n".join(lines)

    def stop_collect_task(task_id: str) -> str:
        """终止一个后台采集任务。

        Args:
            task_id (str): 要终止的任务 id。
        """
        db = SessionLocal()
        try:
            stopped = task_service.request_stop(db, task_id)
        except Exception as exc:  # noqa: BLE001
            return f"终止失败：{exc}"
        finally:
            db.close()
        if stopped:
            return f"已请求终止任务 {task_id}（采集器会在下一步停止）。"
        return f"任务 {task_id} 当前不在运行中，无需终止。"

    return [
        FunctionTool(
            start_collect_task,
            name="StartCollectTask",
            description="把一批 URL 丢进后台采集任务（截图 + DOM 快照），返回任务 id",
            input_schema=_START_SCHEMA,
            permission=_ALLOW,
            is_concurrency_safe=False,
        ),
        FunctionTool(
            list_collect_tasks,
            name="ListCollectTasks",
            description="查看后台采集任务的状态",
            input_schema=_LIST_SCHEMA,
            permission=_ALLOW,
            is_read_only=True,
        ),
        FunctionTool(
            stop_collect_task,
            name="StopCollectTask",
            description="终止一个后台采集任务",
            input_schema=_STOP_SCHEMA,
            permission=_ALLOW,
            is_concurrency_safe=False,
        ),
    ]
