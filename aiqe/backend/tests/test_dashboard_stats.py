"""工作台与自动化报告页的统计口径。"""
import json

from app.modules.dashboard_stats.service import collect_automation_stats
from app.modules.automation_report.service import get_plan_detail


def test_dashboard_counts_broken_and_uses_report_name(tmp_path):
    plan = tmp_path / "AI-自动化测试报告" / "plan-one"
    run = plan / "20261216-103000"
    results = run / "allure-results"
    results.mkdir(parents=True)
    (run / "environment.properties").write_text("plan.name=支付回归\n", encoding="utf-8")
    for status in ("passed", "failed", "broken", "skipped"):
        (results / f"{status}-result.json").write_text(json.dumps({"status": status}))
    (results / "ignore-container.json").write_text("{}")
    stats = collect_automation_stats(str(tmp_path))
    row = stats["lastExecutions"][0]
    assert row["historicalPlan"] is True
    assert row["planName"] == "支付回归"
    assert row["failed"] == stats["failedCases"] == 2
    assert row["total"] == 4
    assert row["passRate"] == 0.25
    report = get_plan_detail(str(tmp_path), plan.name)
    assert report["plan"]["failRate"] == row["failed"] / row["total"]


def test_dashboard_falls_back_to_yaml_and_respects_aggregate_counts(tmp_path):
    plan = tmp_path / "AI-自动化测试计划" / "plan-two"
    plan.mkdir(parents=True)
    (plan / "meta.yaml").write_text('name: "登录 #1"\n', encoding="utf-8")
    root = tmp_path / "AI-自动化测试报告" / plan.name
    for i, counts in enumerate(({"failed": 0}, {"failedCount": 1})):
        run = root / f"20261216-10300{i}"
        run.mkdir(parents=True)
        (run / "summary.json").write_text(json.dumps({"total": 1, "broken": 1, **counts}))
    stats = collect_automation_stats(str(tmp_path))
    assert stats["lastExecutions"][0]["historicalPlan"] is False
    assert stats["failedCases"] == 2
    assert stats["lastExecutions"][0]["planName"] == "登录 #1"
    assert stats["lastExecutions"][0]["execId"] == "20261216-103001"
