import json

from app.db.session import SessionLocal
from app.modules.collect_task import queue as task_queue
from app.modules.collect_task import service as task_service


def _clean(db, project_id="p_test_collect"):
    db.execute(
        __import__("sqlalchemy").text(
            "DELETE FROM collect_tasks WHERE project_id = :pid"
        ),
        {"pid": project_id},
    )
    db.commit()


def test_create_and_list_task(monkeypatch):
    # 不真的往队列投递
    monkeypatch.setattr(task_queue, "dispatch", lambda task_id: "queued")
    db = SessionLocal()
    try:
        _clean(db)
        task = task_service.create_task(
            db,
            project_id="p_test_collect",
            user_id="u001",
            module_name="报表",
            urls=["https://example.com/a", "https://example.com/b"],
        )
        assert task["status"] == task_service.STATUS_QUEUED
        assert task["total"] == 2
        assert task["urls"] == ["https://example.com/a", "https://example.com/b"]

        items = task_service.list_tasks(db, project_id="p_test_collect")
        assert len(items) == 1
        assert items[0]["id"] == task["id"]

        # 更新进度与结果
        updated = task_service.update_task(
            db, task["id"], status=task_service.STATUS_RUNNING, progress=1,
            message="正在采集 1/2",
        )
        assert updated["status"] == task_service.STATUS_RUNNING
        assert updated["progress"] == 1

        done = task_service.update_task(
            db, task["id"], status=task_service.STATUS_SUCCESS,
            result_json={"collected": 2},
        )
        assert done["status"] == task_service.STATUS_SUCCESS
        assert done["result"]["collected"] == 2

        # 摘要（给主对话看）
        summary = task_service.pending_summary(db, "p_test_collect")
        assert summary and summary[0]["id"] == task["id"]
        assert summary[0]["status"] == task_service.STATUS_SUCCESS
    finally:
        _clean(db)
        db.close()


def test_stop_task(monkeypatch):
    monkeypatch.setattr(task_queue, "dispatch", lambda task_id: "queued")
    db = SessionLocal()
    try:
        _clean(db)
        task = task_service.create_task(
            db, project_id="p_test_collect", urls=["https://example.com/a"],
        )
        assert task_service.request_stop(db, task["id"]) is True
        assert task_service.get_task(db, task["id"])["status"] == task_service.STATUS_CANCELED
        # 已取消的任务再停一次 → 不处理
        assert task_service.request_stop(db, task["id"]) is False
    finally:
        _clean(db)
        db.close()
