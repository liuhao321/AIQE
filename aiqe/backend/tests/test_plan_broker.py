"""测试计划执行接入 RabbitMQ 的分发 / 降级 / 取消逻辑

不真正连 RabbitMQ、也不真正起执行器进程：
- 投递用 monkeypatch 打桩 app.common.infra.publish
- 执行入口用 monkeypatch 打桩 _runner.execute_run
"""
from __future__ import annotations

import time
from pathlib import Path

import pytest
import yaml
from sqlalchemy import text

from app.common import infra
from app.config import settings
from app.core.exceptions import BizException
from app.db.session import SessionLocal
from app.modules.automation_plan import _runner, broker, worker

PLAN_DIR_NAME = "AI-自动化测试计划"
RUNS_DIR_NAME = "AI-自动化测试记录"
META_FILE = "meta.yaml"


# ============================================================
# 辅助
# ============================================================
def _make_plan(workspace: Path, plan_id: str = "plan-test-1") -> str:
    """在工作空间里造一个计划目录"""
    d = workspace / PLAN_DIR_NAME / plan_id
    d.mkdir(parents=True, exist_ok=True)
    (d / META_FILE).write_text(
        yaml.safe_dump({"id": plan_id, "name": "测试计划", "flows": []}, allow_unicode=True),
        encoding="utf-8",
    )
    return plan_id


def _write_run_meta(
    workspace: Path,
    plan_id: str,
    run_id: str,
    **extra,
) -> Path:
    """造一份 run 的 meta.yaml（模拟已经在跑的 run）"""
    d = workspace / RUNS_DIR_NAME / plan_id / run_id
    d.mkdir(parents=True, exist_ok=True)
    meta = {
        "runId": run_id,
        "planId": plan_id,
        "startedAt": int(time.time() * 1000),
        "endedAt": None,
        "durationMs": None,
        "status": "running",
        "exitCode": None,
        "command": "aiqe-test-runner test",
        "skillsDir": ".aiqe/skills",
        "systemPrompt": "提示词",
        "flowCount": 0,
        "passedFlowCount": 0,
        "failedFlowCount": 0,
        "error": None,
        "notification": {"channels": [], "recipients": ""},
        "dispatch": "broker",
        "cancelRequested": False,
    }
    meta.update(extra)
    p = d / META_FILE
    p.write_text(
        yaml.safe_dump(meta, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    return p


def _insert_project(workspace: Path) -> str:
    """往 projects 表塞一条（测试期间 conftest 负责清空 / 还原）"""
    pid = "ptest01"
    now = int(time.time() * 1000)
    db = SessionLocal()
    try:
        db.execute(
            text(
                "INSERT INTO projects (id, name, description, workspace_path, "
                "is_active, is_default, is_deleted, created_at, updated_at) "
                "VALUES (:i, :n, '', :w, 1, 0, 0, :t, :t)"
            ),
            {"i": pid, "n": "计划队列测试项目", "w": str(workspace), "t": now},
        )
        db.commit()
    finally:
        db.close()
    return pid


# ============================================================
# 队列名配置
# ============================================================
def test_plan_queue_names_configured():
    assert settings.PLAN_RUN_QUEUE == "aiqe.plan.run"
    assert settings.PLAN_RUN_DLQ == "aiqe.plan.run.dlq"
    assert broker.plan_queue_name() == settings.PLAN_RUN_QUEUE
    assert broker.plan_dlq_name() == settings.PLAN_RUN_DLQ
    # 不能抢采集用的队列
    assert settings.PLAN_RUN_QUEUE != settings.COLLECT_QUEUE
    assert settings.PLAN_RUN_DLQ != settings.COLLECT_DLQ


# ============================================================
# 分发：投递成功 → broker
# ============================================================
def test_dispatch_run_publishes_to_broker(tmp_path, monkeypatch):
    plan_id = _make_plan(tmp_path)
    published: dict = {}

    def fake_publish(queue, payload):
        published["queue"] = queue
        published["payload"] = payload
        return True

    monkeypatch.setattr(infra, "publish", fake_publish)

    def should_not_run(*args, **kwargs):
        raise AssertionError("投递成功时不应在本机执行")

    monkeypatch.setattr(_runner, "execute_run", should_not_run)

    res = broker.dispatch_run(
        str(tmp_path), plan_id, "run-1", ".aiqe/skills", "提示词"
    )

    assert res["dispatch"] == "broker"
    assert res["queue"] == settings.PLAN_RUN_QUEUE
    assert published["queue"] == settings.PLAN_RUN_QUEUE

    msg = published["payload"]
    assert msg["type"] == "plan_run"
    assert msg["workspacePath"] == str(tmp_path)
    assert msg["planId"] == plan_id
    assert msg["runId"] == "run-1"
    assert msg["skillsDir"] == ".aiqe/skills"
    assert msg["systemPrompt"] == "提示词"


# ============================================================
# 分发：投递失败 → 退化成本机执行
# ============================================================
def test_dispatch_run_falls_back_to_local(tmp_path, monkeypatch):
    plan_id = _make_plan(tmp_path)
    monkeypatch.setattr(infra, "publish", lambda queue, payload: False)

    called: dict = {}

    def fake_execute(
        workspace_path,
        plan_id,
        run_id,
        skills_dir,
        system_prompt,
        dispatch="local",
    ):
        called.update({
            "workspace_path": workspace_path,
            "plan_id": plan_id,
            "run_id": run_id,
            "skills_dir": skills_dir,
            "system_prompt": system_prompt,
            "dispatch": dispatch,
        })
        return {"runId": run_id, "status": "running"}

    monkeypatch.setattr(_runner, "execute_run", fake_execute)

    res = broker.dispatch_run(
        str(tmp_path), plan_id, "run-2", ".aiqe/skills", "提示词"
    )

    assert res["dispatch"] == "local"
    assert res["queue"] == ""
    assert called["run_id"] == "run-2"
    assert called["plan_id"] == plan_id
    assert called["dispatch"] == "local"


# ============================================================
# 准备阶段：run 记录先落盘（status=queued）
# ============================================================
def test_prepare_run_writes_queued_meta(tmp_path):
    plan_id = _make_plan(tmp_path)
    info = _runner.prepare_run(str(tmp_path), plan_id, ".aiqe/skills", "提示词")

    assert info["status"] == "queued"
    assert info["runId"]

    meta = _runner.read_run_meta(str(tmp_path), plan_id, info["runId"])
    assert meta["status"] == "queued"
    assert meta["cancelRequested"] is False
    assert meta["skillsDir"] == ".aiqe/skills"


# ============================================================
# 取消：写 meta 标记 → 跨进程生效
# ============================================================
def test_cancel_run_marks_meta_for_cross_process(tmp_path):
    plan_id = _make_plan(tmp_path)
    _write_run_meta(tmp_path, plan_id, "run-x", status="running")

    res = _runner.cancel_run(str(tmp_path), plan_id, "run-x")

    assert res["status"] == "cancelled"
    assert res["cancelRequested"] is True
    meta = _runner.read_run_meta(str(tmp_path), plan_id, "run-x")
    assert meta["cancelRequested"] is True


def test_cancel_run_rejects_finished_run(tmp_path):
    plan_id = _make_plan(tmp_path)
    _write_run_meta(tmp_path, plan_id, "run-y", status="completed")

    with pytest.raises(BizException):
        _runner.cancel_run(str(tmp_path), plan_id, "run-y")


def test_cancel_run_rejects_unknown_run(tmp_path):
    plan_id = _make_plan(tmp_path)
    with pytest.raises(BizException):
        _runner.cancel_run(str(tmp_path), plan_id, "run-missing")


# ============================================================
# worker：失败进死信 / 消息非法直接报错
# ============================================================
def test_worker_dead_letters_failed_run(tmp_path, monkeypatch):
    plan_id = _make_plan(tmp_path)
    monkeypatch.setattr(
        worker._runner, "execute_run", lambda *a, **k: {"runId": "run-w"}
    )
    monkeypatch.setattr(
        worker._runner,
        "wait_run_finished",
        lambda *a, **k: {"status": "failed", "error": "执行器退出码 1"},
    )
    dlq: list = []
    monkeypatch.setattr(
        worker.broker,
        "publish_to_dlq",
        lambda msg, err: dlq.append((msg, err)) or True,
    )

    msg = broker.build_run_message(
        str(tmp_path), plan_id, "run-w", ".aiqe/skills", "提示词"
    )
    res = worker.handle_message(msg)

    assert res["status"] == "failed"
    assert res["deadLettered"] is True
    assert dlq and dlq[0][1] == "执行器退出码 1"


def test_worker_acks_completed_run_without_dead_letter(tmp_path, monkeypatch):
    plan_id = _make_plan(tmp_path)
    monkeypatch.setattr(
        worker._runner, "execute_run", lambda *a, **k: {"runId": "run-ok"}
    )
    monkeypatch.setattr(
        worker._runner,
        "wait_run_finished",
        lambda *a, **k: {"status": "completed"},
    )
    dlq: list = []
    monkeypatch.setattr(
        worker.broker,
        "publish_to_dlq",
        lambda msg, err: dlq.append((msg, err)) or True,
    )

    msg = broker.build_run_message(
        str(tmp_path), plan_id, "run-ok", ".aiqe/skills", "提示词"
    )
    res = worker.handle_message(msg)

    assert res["status"] == "completed"
    assert res["deadLettered"] is False
    assert dlq == []


def test_worker_rejects_invalid_message():
    with pytest.raises(ValueError):
        worker.handle_message({"type": "unknown"})
    with pytest.raises(ValueError):
        worker.handle_message({"type": "plan_run"})


# ============================================================
# 接口层：POST /run 的两条路径
# ============================================================
def test_run_endpoint_dispatches_to_broker(client, auth_header, tmp_path, monkeypatch):
    plan_id = _make_plan(tmp_path)
    pid = _insert_project(tmp_path)
    monkeypatch.setattr(infra, "publish", lambda queue, payload: True)

    def should_not_run(*args, **kwargs):
        raise AssertionError("投递成功时不应在本机执行")

    monkeypatch.setattr(_runner, "execute_run", should_not_run)

    r = client.post(
        f"/api/automation-plans/{plan_id}/run",
        params={"projectId": pid},
        headers=auth_header,
        json={"skillsDir": ".aiqe/skills", "systemPrompt": "提示词"},
    )

    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    data = body["data"]
    # 原有字段一个都不能少
    assert data["runId"]
    assert data["status"] == "queued"
    assert data["startedAt"]
    assert data["command"]
    # 新增字段
    assert data["dispatch"] == "broker"
    assert data["queue"] == settings.PLAN_RUN_QUEUE


def test_run_endpoint_falls_back_to_local(client, auth_header, tmp_path, monkeypatch):
    plan_id = _make_plan(tmp_path)
    pid = _insert_project(tmp_path)
    monkeypatch.setattr(infra, "publish", lambda queue, payload: False)

    called: dict = {}

    def fake_execute(
        workspace_path,
        plan_id,
        run_id,
        skills_dir,
        system_prompt,
        dispatch="local",
    ):
        called["run_id"] = run_id
        called["dispatch"] = dispatch
        return {"runId": run_id, "status": "running"}

    monkeypatch.setattr(_runner, "execute_run", fake_execute)

    r = client.post(
        f"/api/automation-plans/{plan_id}/run",
        params={"projectId": pid},
        headers=auth_header,
        json={"skillsDir": ".aiqe/skills", "systemPrompt": "提示词"},
    )

    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    data = body["data"]
    assert data["dispatch"] == "local"
    assert data["status"] == "running"
    assert called["run_id"] == data["runId"]
    assert called["dispatch"] == "local"
