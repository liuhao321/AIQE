"""后台采集任务：任务记录 + 状态流转

**为什么要有这张表**：采集是**长任务**（几十个页面要跑好几分钟）。
在主对话里同步跑会把对话占住；拆成后台任务后，主对话只拿到 task_id，
任务状态由这里记录，AI 下一轮就能知道「任务完成了吗」。

状态流转：

    queued ──► running ──► success
                    └────► failed
                    └────► canceled   （用户终止）

**状态存在两处**：MySQL（权威、可查历史）+ Redis（运行态，快读）。
Redis 不可用时只靠 MySQL，功能不受影响（见 app/common/infra.py）。
"""
from __future__ import annotations

import json
import logging
import time
import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.common import infra
from app.core.exceptions import BizException, NotFound

logger = logging.getLogger("app.collect_task.service")

STATUS_QUEUED = "queued"
STATUS_RUNNING = "running"
STATUS_SUCCESS = "success"
STATUS_FAILED = "failed"
STATUS_CANCELED = "canceled"

RUNNING_STATUSES = (STATUS_QUEUED, STATUS_RUNNING)

_MAX_LIST = 50


def _now_ms() -> int:
    return int(time.time() * 1000)


def _redis_key(task_id: str) -> str:
    return f"aiqe:collect_task:{task_id}"


def _row_to_dict(row) -> dict:
    data = dict(row._mapping)
    try:
        data["urls"] = json.loads(data.get("urls_json") or "[]")
    except (TypeError, ValueError):
        data["urls"] = []
    try:
        data["result"] = json.loads(data.get("result_json") or "{}")
    except (TypeError, ValueError):
        data["result"] = {}
    data.pop("urls_json", None)
    data.pop("result_json", None)
    return data


def create_task(
    db: Session,
    *,
    project_id: str,
    user_id: str = "",
    agent_id: str = "",
    session_id: str = "",
    base_url: str = "",
    module_name: str = "",
    urls: list[str] | None = None,
    task_type: str = "web_collect",
) -> dict:
    """建一个采集任务（queued）"""
    task_id = f"ct{int(time.time() * 1000)}{uuid.uuid4().hex[:6]}"
    now = _now_ms()
    url_list = [u for u in (urls or []) if u]
    db.execute(
        text(
            "INSERT INTO collect_tasks "
            "(id, project_id, user_id, agent_id, session_id, task_type, base_url, "
            " module_name, urls_json, status, progress, total, message, result_json, "
            " output_dir, artifact_prefix, created_at, updated_at) "
            "VALUES (:id, :pid, :uid, :aid, :sid, :tt, :base, :mod, :urls, :st, "
            " 0, :total, '', '{}', '', '', :now, :now)"
        ),
        {
            "id": task_id,
            "pid": project_id,
            "uid": user_id,
            "aid": agent_id,
            "sid": session_id,
            "tt": task_type,
            "base": base_url or "",
            "mod": module_name or "",
            "urls": json.dumps(url_list, ensure_ascii=False),
            "st": STATUS_QUEUED,
            "total": len(url_list),
            "now": now,
        },
    )
    db.commit()
    logger.info("[collect_task] 创建任务 %s（%d 个 URL）", task_id, len(url_list))
    return get_task(db, task_id) or {}


def get_task(db: Session, task_id: str) -> dict | None:
    row = db.execute(
        text("SELECT * FROM collect_tasks WHERE id = :id"), {"id": task_id}
    ).fetchone()
    if row is None:
        return None
    data = _row_to_dict(row)
    # Redis 里可能有更实时的进度（worker 边跑边写）
    live = infra.redis_state(_redis_key(task_id))
    if live:
        for k in ("status", "message"):
            if live.get(k) not in (None, ""):
                data[k] = live[k]
        # Redis 里都是字符串，进度/总数要转回整数
        for k in ("progress", "total"):
            if live.get(k) not in (None, ""):
                try:
                    data[k] = int(live[k])
                except (TypeError, ValueError):
                    pass
    return data


def list_tasks(
    db: Session, project_id: str = "", user_id: str = "", limit: int = 20
) -> list[dict]:
    limit = max(1, min(int(limit or 20), _MAX_LIST))
    sql = "SELECT * FROM collect_tasks WHERE 1=1"
    params: dict = {}
    if project_id:
        sql += " AND project_id = :pid"
        params["pid"] = project_id
    if user_id:
        sql += " AND user_id = :uid"
        params["uid"] = user_id
    sql += " ORDER BY created_at DESC LIMIT :lim"
    params["lim"] = limit
    rows = db.execute(text(sql), params).fetchall()
    return [_row_to_dict(r) for r in rows]


def update_task(db: Session, task_id: str, **fields) -> dict | None:
    """更新任务状态 / 进度 / 结果"""
    allowed = {
        "status", "progress", "total", "message", "result_json",
        "output_dir", "artifact_prefix",
    }
    sets: list[str] = []
    params: dict = {"id": task_id, "now": _now_ms()}
    for key, value in fields.items():
        if key not in allowed:
            continue
        if key == "result_json" and not isinstance(value, str):
            value = json.dumps(value, ensure_ascii=False)
        sets.append(f"{key} = :{key}")
        params[key] = value
    if not sets:
        return get_task(db, task_id)
    sets.append("updated_at = :now")
    db.execute(
        text(f"UPDATE collect_tasks SET {', '.join(sets)} WHERE id = :id"), params
    )
    db.commit()

    # 运行态同步到 Redis（快读）
    live = {k: str(v) for k, v in fields.items() if k in ("status", "progress", "total", "message")}
    if live:
        infra.redis_set_state(_redis_key(task_id), live)
    return get_task(db, task_id)


def request_stop(db: Session, task_id: str) -> bool:
    """请求终止任务（worker 会在下一步检查这个标记）"""
    task = get_task(db, task_id)
    if task is None:
        raise NotFound("任务不存在")
    if task["status"] not in RUNNING_STATUSES:
        return False
    update_task(db, task_id, status=STATUS_CANCELED, message="用户已终止")
    return True


def is_stop_requested(db: Session, task_id: str) -> bool:
    task = get_task(db, task_id)
    return bool(task) and task.get("status") == STATUS_CANCELED


def pending_summary(db: Session, project_id: str) -> list[dict]:
    """最近的任务摘要（给 AI 看：跑完了没有）"""
    rows = list_tasks(db, project_id=project_id, limit=5)
    return [
        {
            "id": r["id"],
            "status": r["status"],
            "progress": r["progress"],
            "total": r["total"],
            "message": r["message"],
            "outputDir": r["output_dir"],
            "module": r["module_name"],
        }
        for r in rows
    ]
