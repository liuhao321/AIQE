"""报告产物上传对象存储（MinIO）测试

- 上传成功 → 列表 / 详情带 downloadUrl + artifactObject
- MinIO 不可用 → 报告照常返回，接口不报错，只是没有链接
- 对象名包含 projectId 与相对工作空间的路径
- download-link 接口可刷新链接

全部用 monkeypatch 打桩 infra.upload_file / infra.presigned_url，**不连真实 MinIO**。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.common import infra
from app.modules.automation_report import _artifact


PLAN_ID = "plan-A"
EXEC_ID = "20260101-100000"


@pytest.fixture
def fake_minio(monkeypatch):
    """打桩 MinIO：记录上传对象名，生成假预签名链接"""
    state = {"uploads": [], "links": []}

    def _upload(local_path: str, object_name: str) -> str:
        state["uploads"].append((local_path, object_name))
        return object_name

    def _presigned(object_name: str, expires_seconds: int = 3600) -> str:
        state["links"].append((object_name, expires_seconds))
        return f"http://minio.local/aiqe-artifacts/{object_name}?X-Amz-Expires={expires_seconds}"

    monkeypatch.setattr(infra, "upload_file", _upload)
    monkeypatch.setattr(infra, "presigned_url", _presigned)
    return state


@pytest.fixture
def broken_minio(monkeypatch):
    """打桩 MinIO 不可用：上传与预签名都返回空串"""
    monkeypatch.setattr(infra, "upload_file", lambda local_path, object_name: "")
    monkeypatch.setattr(infra, "presigned_url", lambda object_name, expires_seconds=3600: "")


@pytest.fixture
def artifact_workspace(tmp_path):
    """工作空间：含一份带 allure 报告与结果 JSON 的执行"""
    ws = tmp_path / "artifact-ws"
    exec_dir = ws / "AI-自动化测试报告" / PLAN_ID / EXEC_ID
    (exec_dir / "allure-results").mkdir(parents=True)
    (exec_dir / "allure-report" / "widgets").mkdir(parents=True)

    (exec_dir / "environment.properties").write_text(
        f"plan.id={PLAN_ID}\nplan.name=测试计划名\n", encoding="utf-8"
    )
    (exec_dir / "allure-results" / f"{EXEC_ID}-result.json").write_text(
        json.dumps({
            "name": "case-1",
            "status": "passed",
            "start": 1_790_000_000_000,
            "stop": 1_790_000_046_227,
            "uuid": "uuid-1",
        }, ensure_ascii=False),
        encoding="utf-8",
    )
    (exec_dir / "allure-report" / "index.html").write_text(
        "<html><body>report</body></html>", encoding="utf-8"
    )
    (exec_dir / "allure-report" / "widgets" / "summary.json").write_text(
        "{}", encoding="utf-8"
    )
    return ws


@pytest.fixture
def artifact_project(client, auth_header, artifact_workspace):
    """新建 workspace_path = artifact_workspace 的项目"""
    body = {"name": "产物上传项目"}
    r = client.post("/api/projects", headers=auth_header, json=body)
    assert r.json()["ok"] is True, r.json()
    import shutil
    shutil.copytree(artifact_workspace, r.json()["data"]["workspacePath"], dirs_exist_ok=True)
    return r.json()["data"]


# ============================================================
# 上传成功 → 带链接
# ============================================================

def test_executions_carry_download_url(client, auth_header, artifact_project, fake_minio):
    """上传成功：执行列表带 downloadUrl / artifactObject"""
    pid = artifact_project["id"]
    r = client.get(
        "/api/automation-reports/plans/plan-A/executions",
        headers=auth_header,
        params={"projectId": pid},
    )
    assert r.json()["ok"] is True, r.json()
    executions = r.json()["data"]
    assert len(executions) == 1

    e0 = executions[0]
    assert e0["artifactObject"], "artifactObject 不应为空"
    assert e0["downloadUrl"].startswith("http://minio.local/aiqe-artifacts/")

    # 原有字段一个都不能少
    for key in ("id", "planId", "planName", "executionAt", "caseCount",
                "passedCount", "failedCount", "durationMs", "durationText", "status"):
        assert key in e0, f"missing {key}"


def test_execution_detail_carry_download_url(client, auth_header, artifact_project, fake_minio):
    """执行详情也带链接"""
    pid = artifact_project["id"]
    r = client.get(
        f"/api/automation-reports/executions/{PLAN_ID}/{EXEC_ID}",
        headers=auth_header,
        params={"projectId": pid},
    )
    assert r.json()["ok"] is True, r.json()
    d = r.json()["data"]
    assert d["downloadUrl"]
    assert d["artifactObject"]
    assert d["caseCount"] == 1


def test_object_name_contains_project_and_relpath(client, auth_header, artifact_project, fake_minio):
    """对象名 = <projectId>/<相对工作空间的路径>"""
    pid = artifact_project["id"]
    r = client.get(
        f"/api/automation-reports/executions/{PLAN_ID}/{EXEC_ID}",
        headers=auth_header,
        params={"projectId": pid},
    )
    assert r.json()["ok"] is True, r.json()

    uploaded = [obj for _, obj in fake_minio["uploads"]]
    assert uploaded, "应有上传发生"

    html_obj = next(o for o in uploaded if o.endswith("allure-report/index.html"))
    assert html_obj.startswith(f"{pid}/")
    assert f"{PLAN_ID}/{EXEC_ID}/allure-report/index.html" in html_obj

    result_obj = next(o for o in uploaded if o.endswith(".json") and "allure-results" in o)
    assert result_obj.startswith(f"{pid}/")


def test_upload_record_saved_as_json(client, auth_header, artifact_project, artifact_workspace, fake_minio):
    """上传记录落成本地 JSON（存对象名，不存链接）"""
    pid = artifact_project["id"]
    client.get(
        f"/api/automation-reports/executions/{PLAN_ID}/{EXEC_ID}",
        headers=auth_header,
        params={"projectId": pid},
    )
    record = Path(artifact_project["workspacePath"]) / ".aiqe" / "artifacts" / PLAN_ID / f"{EXEC_ID}.json"
    assert record.is_file(), "应写上传记录"
    data = json.loads(record.read_text(encoding="utf-8"))
    assert data["projectId"] == pid
    assert data["primaryObject"].endswith("allure-report/index.html")
    # 记录里只有对象名，没有链接（链接有有效期，现算）
    assert "downloadUrl" not in data
    assert "http" not in json.dumps(data, ensure_ascii=False)


# ============================================================
# MinIO 不可用 → 降级
# ============================================================

def test_minio_unavailable_still_returns_report(client, auth_header, artifact_project, broken_minio):
    """MinIO 不可用：报告照常返回，接口不报错，只是没有链接"""
    pid = artifact_project["id"]
    r = client.get(
        f"/api/automation-reports/executions/{PLAN_ID}/{EXEC_ID}",
        headers=auth_header,
        params={"projectId": pid},
    )
    assert r.json()["ok"] is True, r.json()
    d = r.json()["data"]
    assert d["caseCount"] == 1
    assert d["status"] == "passed"
    assert d["downloadUrl"] == ""
    assert d["artifactObject"] == ""


def test_minio_unavailable_list_not_broken(client, auth_header, artifact_project, broken_minio):
    """MinIO 不可用：列表接口照常返回"""
    pid = artifact_project["id"]
    r = client.get(
        "/api/automation-reports/plans",
        headers=auth_header,
        params={"projectId": pid},
    )
    assert r.json()["ok"] is True, r.json()
    assert len(r.json()["data"]) == 1

    r2 = client.get(
        "/api/automation-reports/plans/plan-A/executions",
        headers=auth_header,
        params={"projectId": pid},
    )
    assert r2.json()["ok"] is True, r2.json()
    e0 = r2.json()["data"][0]
    assert e0["downloadUrl"] == ""
    assert e0["artifactObject"] == ""


def test_download_link_endpoint_works(client, auth_header, artifact_project, fake_minio):
    """download-link 接口返回有效期内的链接"""
    pid = artifact_project["id"]
    r = client.get(
        f"/api/automation-reports/executions/{PLAN_ID}/{EXEC_ID}/download-link",
        headers=auth_header,
        params={"projectId": pid},
    )
    assert r.json()["ok"] is True, r.json()
    d = r.json()["data"]
    assert d["planId"] == PLAN_ID
    assert d["executionId"] == EXEC_ID
    assert d["downloadUrl"].startswith("http://minio.local/aiqe-artifacts/")
    assert d["expiresInSeconds"] == _artifact.LINK_TTL_SECONDS
    assert fake_minio["links"], "应调用过预签名"
    assert fake_minio["links"][-1][1] == _artifact.LINK_TTL_SECONDS


def test_download_link_endpoint_degrades(client, auth_header, artifact_project, broken_minio):
    """MinIO 不可用：download-link 接口不报错，返回空链接"""
    pid = artifact_project["id"]
    r = client.get(
        f"/api/automation-reports/executions/{PLAN_ID}/{EXEC_ID}/download-link",
        headers=auth_header,
        params={"projectId": pid},
    )
    assert r.json()["ok"] is True, r.json()
    assert r.json()["data"]["downloadUrl"] == ""


def test_download_link_404_for_unknown_execution(client, auth_header, artifact_project, fake_minio):
    """不存在的执行 → 404（业务异常）"""
    pid = artifact_project["id"]
    r = client.get(
        f"/api/automation-reports/executions/{PLAN_ID}/20991231-235959/download-link",
        headers=auth_header,
        params={"projectId": pid},
    )
    assert r.json()["ok"] is False, r.json()


# ============================================================
# 单元级：对象名规则
# ============================================================

def test_object_name_for_rule():
    """对象名规则：<projectId>/<相对工作空间的路径>"""
    assert _artifact.object_name_for(
        "p261214201056533", "AI-自动化测试报告/20261215-101010/report.html"
    ) == "p261214201056533/AI-自动化测试报告/20261215-101010/report.html"
    assert _artifact.object_name_for("", "a/b") == ""
    assert _artifact.object_name_for("p1", "") == ""


def test_collect_artifacts_scope(artifact_workspace):
    """交付物 = allure 报告 + 结果 JSON + 环境快照"""
    exec_dir = artifact_workspace / "AI-自动化测试报告" / PLAN_ID / EXEC_ID
    names = sorted(p.name for p in _artifact.collect_artifacts(exec_dir))
    # 期望值也要按 sorted 的顺序排（数字开头的那条排最前）
    assert names == sorted(
        ["environment.properties", "index.html", "summary.json", f"{EXEC_ID}-result.json"]
    )
