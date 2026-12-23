from pathlib import Path
import yaml

from app.modules.automation_plan.preflight import check_plan


def put(file: Path, body):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(yaml.safe_dump(body), encoding="utf-8")


def test_check_plan_variable_names_only_and_prior_outputs(tmp_path):
    for key, values in [("Test", {"LOGIN": "private-value"}), ("default", {"LOGIN": "u", "PASS": "p"})]:
        d = tmp_path / "AI-环境变量" / key
        put(d / "meta.yaml", {"enabled": True})
        put(d / "env_var.yaml", values)
    put(tmp_path / "AI-自动化测试编排" / "a.yaml", {"case_flows": [{"tasks": [
        {"detail": "{{ LOGIN }}", "output": [{"name": "ID"}]},
        {"input": {"a": "{{ID}}", "b": "{{PASS}}"}, "detail": "{{input.a}}"},
    ]}]})
    result = check_plan(str(tmp_path), [{"sourceFlowFile": "a.yaml", "sourceFlowId": "a"}])
    assert result["references"] == ["LOGIN", "PASS"]
    assert result["missingByEnv"] == {"Test": ["PASS"], "default": []}
    assert result["taskCount"] == 2
    assert "private-value" not in str(result)


def test_unavailable_flow_is_reported(tmp_path):
    put(tmp_path / "AI-自动化测试编排" / "empty.yaml", {"case_flows": []})
    result = check_plan(str(tmp_path), [
        {"sourceFlowFile": name + ".yaml", "sourceFlowId": name}
        for name in ["empty", "gone"]
    ])
    assert result["unavailableFlows"] == ["empty", "gone"]
    assert result["taskCount"] == 0
