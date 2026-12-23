"""automation_report 模块测试

- 路径安全校验（plan_id / exec_id 注入保护）
- 列表接口（空目录、含报告目录）
- 计划详情 + 执行列表
- 单次执行详情 + 自封装报告
- 下载 zip（含 PK 头）
- 删除接口
- 404（不存在的 plan/exec）
- 未传 projectId
"""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pytest


# ============================================================
# 工具
# ============================================================

def _seed_one_execution(ws: Path, plan_id: str, exec_id: str, status: str = "passed") -> None:
    """在工作空间下种一份计划+执行的最小可用结构"""
    plan_dir = ws / "AI-自动化测试报告" / plan_id
    exec_dir = plan_dir / exec_id
    (exec_dir / "allure-results").mkdir(parents=True, exist_ok=True)

    # environment.properties（取最近一次写的）
    (exec_dir / "environment.properties").write_text(
        f"plan.id={plan_id}\nplan.name=测试计划名\n",
        encoding="utf-8",
    )

    # 一条 result.json（决定 status / caseCount / duration）
    payload = {
        "name": f"case-of-{exec_id}",
        "status": status,
        "start": 1_790_000_000_000,
        "stop":  1_790_000_046_227,
        "uuid": f"uuid-{exec_id}",
    }
    # 用 allure 标准命名 {exec_id}-result.json
    (exec_dir / "allure-results" / f"{exec_id}-result.json").write_text(
        json.dumps(payload, ensure_ascii=False),
        encoding="utf-8",
    )


def _seed_one_execution_custom_name(ws: Path, plan_id: str, exec_id: str) -> None:
    """种一份用自定义命名 result-{n}.json（非 allure 标准）的执行"""
    plan_dir = ws / "AI-自动化测试报告" / plan_id
    exec_dir = plan_dir / exec_id
    (exec_dir / "allure-results").mkdir(parents=True, exist_ok=True)
    (exec_dir / "environment.properties").write_text(
        f"plan.id={plan_id}\nplan.name=测试计划名\n", encoding="utf-8",
    )
    payload = {
        "name": f"case-of-{exec_id}",
        "status": "passed",
        "start": 1_790_001_000_000,
        "stop":  1_790_001_046_227,
        "uuid": f"uuid-{exec_id}",
    }
    # 非标准命名：result-1.json（无 -result 后缀）
    (exec_dir / "allure-results" / "result-1.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8",
    )


@pytest.fixture
def seeded_workspace(tmp_path):
    """种一个含 2 个计划 / 各 2 次执行 的工作空间，返回 Path"""
    ws = tmp_path / "report-ws"
    ws.mkdir()
    _seed_one_execution(ws, "plan-A", "20260101-100000", "passed")
    _seed_one_execution(ws, "plan-A", "20260101-110000", "failed")
    _seed_one_execution(ws, "plan-B", "20260101-120000", "broken")
    _seed_one_execution(ws, "plan-B", "20260101-130000", "passed")
    return ws


@pytest.fixture
def report_project(client, auth_header, seeded_workspace):
    """新建一个 workspace_path = seeded_workspace 的项目，返回项目 dict"""
    body = {
        "name": "测试报告项目",
    }
    r = client.post("/api/projects", headers=auth_header, json=body)
    assert r.json()["ok"] is True, r.json()
    import shutil
    shutil.copytree(seeded_workspace, r.json()["data"]["workspacePath"], dirs_exist_ok=True)
    return r.json()["data"]


# ============================================================
# 列表
# ============================================================

def test_list_plans_empty(client, auth_header, tmp_path):
    """workspace 下没有 AI-自动化测试报告/ → 空数组"""
    body = {"name": "空项目"}
    (tmp_path / "empty-ws").mkdir()
    r = client.post("/api/projects", headers=auth_header, json=body)
    pid = r.json()["data"]["id"]

    r2 = client.get("/api/automation-reports/plans", headers=auth_header, params={"projectId": pid})
    assert r2.json()["ok"] is True
    assert r2.json()["data"] == []


def test_list_plans_with_reports(client, auth_header, report_project):
    pid = report_project["id"]
    r = client.get("/api/automation-reports/plans", headers=auth_header, params={"projectId": pid})
    assert r.json()["ok"] is True
    plans = r.json()["data"]
    assert len(plans) == 2
    ids = {p["id"] for p in plans}
    assert ids == {"plan-A", "plan-B"}

    p_a = next(p for p in plans if p["id"] == "plan-A")
    assert p_a["executionCount"] == 2
    # plan-A: 1 passed + 1 failed → 50% / 50%
    assert p_a["passRate"] == 0.5
    assert p_a["failRate"] == 0.5
    assert p_a["name"] == "测试计划名"


# ============================================================
# 计划详情
# ============================================================

def test_get_plan_detail(client, auth_header, report_project):
    pid = report_project["id"]
    r = client.get(
        "/api/automation-reports/plans/plan-A",
        headers=auth_header,
        params={"projectId": pid},
    )
    assert r.json()["ok"] is True
    data = r.json()["data"]
    assert data["plan"]["id"] == "plan-A"
    execs = data["executions"]
    assert len(execs) == 2
    # 执行按目录名倒序
    assert execs[0]["id"] > execs[1]["id"]
    # 字段齐全
    e0 = execs[0]
    for key in ("id", "planId", "planName", "executionAt",
                "caseCount", "passedCount", "failedCount",
                "durationMs", "durationText", "status"):
        assert key in e0, f"missing {key}"


def test_get_plan_only_executions(client, auth_header, report_project):
    pid = report_project["id"]
    r = client.get(
        "/api/automation-reports/plans/plan-A/executions",
        headers=auth_header,
        params={"projectId": pid},
    )
    assert r.json()["ok"] is True
    assert isinstance(r.json()["data"], list)
    assert len(r.json()["data"]) == 2


# ============================================================
# 单次执行详情
# ============================================================

def test_get_execution_detail(client, auth_header, report_project):
    pid = report_project["id"]
    r = client.get(
        "/api/automation-reports/executions/plan-A/20260101-100000",
        headers=auth_header,
        params={"projectId": pid},
    )
    assert r.json()["ok"] is True
    d = r.json()["data"]
    assert d["id"] == "20260101-100000"
    assert d["planId"] == "plan-A"
    assert d["caseCount"] == 1
    assert d["passedCount"] == 1
    assert d["failedCount"] == 0
    assert d["status"] == "passed"
    assert isinstance(d["cases"], list)
    assert len(d["cases"]) == 1
    assert d["cases"][0]["status"] == "passed"


def test_get_custom_report(client, auth_header, report_project):
    pid = report_project["id"]
    r = client.get(
        "/api/automation-reports/executions/plan-A/20260101-100000/custom-report",
        headers=auth_header,
        params={"projectId": pid},
    )
    assert r.json()["ok"] is True
    cr = r.json()["data"]
    assert cr["executionId"] == "20260101-100000"
    assert cr["passRate"] == 1.0
    assert cr["failRate"] == 0.0
    assert "environment" in (cr.get("raw") or {})


# ============================================================
# 下载
# ============================================================

def test_download_execution(client, auth_header, report_project):
    pid = report_project["id"]
    r = client.get(
        "/api/automation-reports/executions/plan-A/20260101-100000/download",
        headers=auth_header,
        params={"projectId": pid},
    )
    assert r.status_code == 200
    body = r.content
    assert body[:2] == b"PK", "download should be a zip"
    cd = r.headers.get("content-disposition", "")
    assert "attachment" in cd
    # zip 能解析
    zf = zipfile.ZipFile(io.BytesIO(body))
    names = zf.namelist()
    assert any(n.endswith("environment.properties") for n in names)
    assert any(n.endswith("allure-results/20260101-100000-result.json") for n in names)


# ============================================================
# 删除
# ============================================================

def test_delete_execution(client, auth_header, report_project, seeded_workspace):
    pid = report_project["id"]
    target = Path(report_project["workspacePath"]) / "AI-自动化测试报告" / "plan-A" / "20260101-100000"
    assert target.exists()

    r = client.delete(
        "/api/automation-reports/executions/plan-A/20260101-100000",
        headers=auth_header,
        params={"projectId": pid},
    )
    assert r.json()["ok"] is True
    assert not target.exists()

    # 列表里少一条
    r2 = client.get(
        "/api/automation-reports/plans/plan-A",
        headers=auth_header,
        params={"projectId": pid},
    )
    assert len(r2.json()["data"]["executions"]) == 1


# ============================================================
# 错误路径
# ============================================================

def test_missing_project_id(client, auth_header):
    r = client.get("/api/automation-reports/plans", headers=auth_header)
    assert r.json()["ok"] is False
    assert "projectId" in r.json()["message"] or "必须" in r.json()["message"]


def test_plan_not_found(client, auth_header, report_project):
    pid = report_project["id"]
    r = client.get(
        "/api/automation-reports/plans/no-such-plan",
        headers=auth_header,
        params={"projectId": pid},
    )
    assert r.json()["ok"] is False


def test_execution_not_found(client, auth_header, report_project):
    pid = report_project["id"]
    r = client.get(
        "/api/automation-reports/executions/plan-A/20990101-000000",
        headers=auth_header,
        params={"projectId": pid},
    )
    assert r.json()["ok"] is False


def test_path_traversal_blocked(client, auth_header, report_project):
    """路径穿越攻击应被 BizException 拦截"""
    pid = report_project["id"]
    # .. 在 plan_id / exec_id 中
    r = client.get(
        "/api/automation-reports/plans/..%2F..%2Fetc",
        headers=auth_header,
        params={"projectId": pid},
    )
    # 路径里有 .. → BizException → ok:false
    assert r.json()["ok"] is False


def test_unauthorized(client):
    """不带 token 应被 401"""
    r = client.get("/api/automation-reports/plans")
    assert r.status_code == 401


def test_custom_result_filename(client, auth_header, tmp_path):
    """非 allure 标准命名（result-N.json）也应被识别"""
    ws = tmp_path / "custom-name-ws"
    ws.mkdir()
    _seed_one_execution_custom_name(ws, "plan-C", "20260201-100000")

    body = {"name": "自定义命名项目"}
    project = client.post("/api/projects", headers=auth_header, json=body).json()["data"]
    pid = project["id"]
    import shutil
    shutil.copytree(ws, project["workspacePath"], dirs_exist_ok=True)

    r = client.get(
        "/api/automation-reports/plans/plan-C",
        headers=auth_header,
        params={"projectId": pid},
    )
    assert r.json()["ok"] is True
    execs = r.json()["data"]["executions"]
    assert len(execs) == 1
    assert execs[0]["caseCount"] == 1
    assert execs[0]["passedCount"] == 1
    assert execs[0]["status"] == "passed"


def test_container_and_attachment_excluded(client, auth_header, tmp_path):
    """-container.json / -attachment.json 不应被当成用例"""
    ws = tmp_path / "filter-ws"
    ws.mkdir()
    plan_dir = ws / "AI-自动化测试报告" / "plan-D"
    exec_dir = plan_dir / "20260202-100000"
    (exec_dir / "allure-results").mkdir(parents=True, exist_ok=True)
    (exec_dir / "environment.properties").write_text("plan.id=plan-D\nplan.name=测试\n", encoding="utf-8")

    # 一个真 result
    (exec_dir / "allure-results" / "uuid1-result.json").write_text(
        json.dumps({"name": "real", "status": "passed",
                    "start": 1_790_002_000_000, "stop": 1_790_002_010_000,
                    "uuid": "uuid1"}, ensure_ascii=False),
        encoding="utf-8",
    )
    # 容器 + 附件不应被计数
    (exec_dir / "allure-results" / "uuid1-container.json").write_text(
        json.dumps({"uuid": "uuid1-container", "children": ["uuid1"]}, ensure_ascii=False),
        encoding="utf-8",
    )
    (exec_dir / "allure-results" / "uuid1-attachment.json").write_text(
        json.dumps({"name": "log", "source": "uuid1-attachment.txt"}, ensure_ascii=False),
        encoding="utf-8",
    )
    (exec_dir / "allure-results" / "uuid1-attachment.txt").write_text("log content", encoding="utf-8")

    body = {"name": "过滤测试项目"}
    project = client.post("/api/projects", headers=auth_header, json=body).json()["data"]
    pid = project["id"]
    import shutil
    shutil.copytree(ws, project["workspacePath"], dirs_exist_ok=True)

    r = client.get(
        "/api/automation-reports/plans/plan-D",
        headers=auth_header,
        params={"projectId": pid},
    )
    assert r.json()["ok"] is True
    execs = r.json()["data"]["executions"]
    assert len(execs) == 1
    # 只有 1 个用例（container/attachment 被排除）
    assert execs[0]["caseCount"] == 1
