"""验证执行器的两种日志格式、旧记录读取与纯文本下载。"""
from importlib import import_module

from app.modules.automation_plan import _runner


def test_pytest_results_are_counted_once_and_in_execution_order():
    log = """
test_plan.py::test_flow_01_b FAILED [ 50%]
test_plan.py::test_flow_00_a PASSED [ 75%]
test_plan.py::test_flow_02_c SKIPPED [100%]
FAILED test_plan.py::test_flow_01_b - MissingConfig: OPENAI_MODEL_NAME
"""
    flows = _runner._parse_flow_status("", "", "", "failed", text=log)
    assert [(f["index"], f["status"]) for f in flows] == [
        (1, "passed"), (2, "failed"), (3, "skipped")
    ]


def test_progress_and_pytest_do_not_double_count():
    log = "→ Flow 1/2\n✓ Flow 1/2\n→ Flow 2/2\ntest_plan.py::test_flow_01_x ERROR"
    flows = _runner._parse_flow_status("", "", "", "failed", text=log)
    assert [f["status"] for f in flows] == ["passed", "failed"]
    assert _runner._parse_flow_status("", "", "", "failed", text="no tests ran") == []


def test_detail_recovers_missing_flows_from_file_without_rewriting(tmp_path):
    d = _runner.run_dir(str(tmp_path), "plan-demo", "run1")
    meta = "status: failed\nflowCount: 0\nerror: null\n"
    (d / "meta.yaml").write_text(meta, encoding="utf-8")
    (d / "output.log").write_text(
        "test_plan.py::test_flow_00_x FAILED\nMissingConfig: OPENAI_MODEL_NAME sample-detail",
        encoding="utf-8",
    )
    data = _runner.get_run_detail(str(tmp_path), "plan-demo", "run1")
    assert data["flowCount"] == data["failedFlowCount"] == 1
    assert "缺少模型配置" in data["error"]
    assert "sample-detail" not in data["error"]
    assert (d / "meta.yaml").read_text(encoding="utf-8") == meta


def test_log_file_is_plain_text(client, auth_header, tmp_path, monkeypatch):
    routes = import_module("app.modules.automation_plan.router")
    monkeypatch.setattr(routes, "_resolve_workspace", lambda db, pid: str(tmp_path))
    d = _runner.run_dir(str(tmp_path), "plan-demo", "run1")
    log = '第一行\n"第二行"\n'
    (d / "output.log").write_text(log, encoding="utf-8")
    resp = client.get(
        "/api/automation-plans/plan-demo/runs/run1/log-file",
        params={"projectId": "p-test"}, headers=auth_header,
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/plain")
    assert resp.text == log
