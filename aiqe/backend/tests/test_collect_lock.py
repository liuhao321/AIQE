import pytest

from app.common import infra
from app.db.session import SessionLocal
from app.modules.collect_task import queue as task_queue
from app.modules.collect_task import runner
from app.modules.collect_task import service as task_service


def _clean(db, project_id="p_test_lock"):
    db.execute(
        __import__("sqlalchemy").text(
            "DELETE FROM collect_tasks WHERE project_id = :pid"
        ),
        {"pid": project_id},
    )
    db.commit()


def test_browser_lock_is_exclusive():
    """CDP 端口是全局的 → 同一时刻只能有一个采集在用浏览器"""
    key = runner.BROWSER_LOCK_KEY
    infra.release_lock(key)
    assert infra.acquire_lock(key, 30) is True
    # 第二个执行者拿不到锁
    assert infra.acquire_lock(key, 30) is False
    infra.release_lock(key)
    assert infra.acquire_lock(key, 30) is True
    infra.release_lock(key)


def test_busy_task_is_requeued_not_failed(monkeypatch):
    """拿不到浏览器锁 → 任务回到队列等待，不算失败"""
    monkeypatch.setattr(task_queue, "dispatch", lambda task_id: "queued")
    db = SessionLocal()
    try:
        _clean(db)
        task = task_service.create_task(
            db, project_id="p_test_lock", urls=["https://example.com/a"],
        )
        # 假装锁被别的任务占着
        monkeypatch.setattr(infra, "acquire_lock", lambda *a, **k: False)
        monkeypatch.setattr("time.sleep", lambda *_: None)
        result = runner._requeue_when_busy(db, task["id"], task)
        assert result.get("requeued") is True
        again = task_service.get_task(db, task["id"])
        assert again["status"] == task_service.STATUS_QUEUED
        assert again["message"] == "等待浏览器空闲…"
    finally:
        _clean(db)
        db.close()


def test_busy_task_gives_up_after_many_retries(monkeypatch):
    """一直抢不到浏览器 → 明确失败，而不是永远排队"""
    monkeypatch.setattr(task_queue, "dispatch", lambda task_id: "queued")
    db = SessionLocal()
    try:
        _clean(db)
        task = task_service.create_task(
            db, project_id="p_test_lock", urls=["https://example.com/a"],
        )
        task = task_service.update_task(
            db, task["id"], result_json={"retries": runner.MAX_QUEUE_RETRIES},
        )
        monkeypatch.setattr("time.sleep", lambda *_: None)
        result = runner._requeue_when_busy(db, task["id"], task)
        assert result.get("requeued") is None
        again = task_service.get_task(db, task["id"])
        assert again["status"] == task_service.STATUS_FAILED
    finally:
        _clean(db)
        db.close()
