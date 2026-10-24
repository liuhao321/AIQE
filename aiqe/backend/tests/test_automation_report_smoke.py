"""Part5 automation_report 冒烟测试（不依赖 pytest）

注：本脚本用 admin/123456 登录拿 token，**只读** AI-自动化测试报告/ 下的目录结构。
不写共享 aiqe_project 表，只读 projects 拿 workspace_path。

前置：在「项目列表」里把某个项目的 workspace_path 指向
  D:\Code\AIQECourse\Phase1\WEB项目-读书屋
（里面已经有 plan-web-20260916-170100-登录成功 → .../ 5 次执行）

用法：
  终端 A: cd Part5/backend && python run.py        # 监听 8003（或 .env 端口）
  终端 B: cd Part5/backend && python tests/test_automation_report_smoke.py
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from urllib.parse import quote, urlencode

sys.stdout.reconfigure(encoding="utf-8")

BASE = os.environ.get("PART5_BASE", "http://127.0.0.1:8003")
ADMIN_USER = os.environ.get("PART5_ADMIN_USER", "admin")
ADMIN_PASS = os.environ.get("PART5_ADMIN_PASS", "123456")


def http(method, path, body=None, query=None, token=None, raw=False):
    # 路径中可能含中文 / 空格 / → 等；用 quote 安全编码（保留 / 不编码）
    url = BASE + quote(path, safe="/:?=&")
    if query:
        url = f"{url}?{urlencode(query)}"
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            if raw:
                return resp.status, resp.read(), dict(resp.headers)
            return resp.status, json.loads(resp.read().decode("utf-8")), dict(resp.headers)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8")), dict(e.headers)
        except Exception:
            return e.code, {"ok": False, "message": str(e)}, {}


def call(method, path, body=None, query=None, token=None, raw=False):
    code, body_or_bytes, headers = http(method, path, body=body, query=query, token=token, raw=raw)
    if raw:
        print(f"  -> {method} {path}  [HTTP {code}] (raw {len(body_or_bytes)} bytes)")
    else:
        print(f"  -> {method} {path}  [HTTP {code}]")
    return code, body_or_bytes, headers


failures: list[str] = []


def check(cond, msg: str):
    if cond:
        print(f"    [PASS] {msg}")
    else:
        print(f"    [FAIL] {msg}")
        failures.append(msg)


def step(name: str):
    print(f"\n=== {name}")


def login() -> str:
    code, body, _ = call("POST", "/api/auth/login", body={"username": ADMIN_USER, "password": ADMIN_PASS})
    if code != 200 or not body.get("ok"):
        raise SystemExit(f"login failed: {body}")
    return body["data"]["token"]


def list_projects(token):
    code, body, _ = call("GET", "/api/projects", token=token)
    if not body.get("ok"):
        raise SystemExit(f"projects failed: {body}")
    return body.get("data") or []


def pick_with_reports(projects):
    """挑一个 workspace_path 包含 AI-自动化测试报告 的项目"""
    for p in projects:
        ws = (p.get("workspacePath") or p.get("workspace_path") or "").strip()
        if ws and "AI-自动化测试报告" in ws:
            return p
    # 兜底：第一个项目
    if not projects:
        raise SystemExit("no project exists; please create one first")
    return projects[0]


def main():
    print(f"Part5 automation-report smoke  ->  {BASE}")
    token = login()
    print(f"[TOKEN ok]\n")
    projects = list_projects(token)
    if not projects:
        print("[FAIL] need at least one project")
        return 1
    project = pick_with_reports(projects)
    pid = project["id"]
    print(f"[PROJECT] id={pid}  name={project['name']}  ws={project.get('workspacePath') or project.get('workspace_path')}\n")

    q = {"projectId": pid}

    step("1. 列出计划")
    code, body, _ = call("GET", "/api/automation-reports/plans", query=q, token=token)
    check(code == 200 and body.get("ok"), "list_plans OK")
    plans = body.get("data") or []
    print(f"    found {len(plans)} plan(s)")
    check(len(plans) >= 1, "at least one plan exists")
    if not plans:
        return 1
    plan = plans[0]
    print(f"    plan: id={plan['id']}, name={plan['name']}, execs={plan['executionCount']}, "
          f"pass={plan['passRate']}, fail={plan['failRate']}")
    check(plan["executionCount"] >= 1, "plan has at least 1 execution")
    check(0.0 <= plan["passRate"] <= 1.0, "passRate in [0, 1]")
    check(0.0 <= plan["failRate"] <= 1.0, "failRate in [0, 1]")

    step("2. 单个计划详情")
    code, body, _ = call(
        "GET",
        f"/api/automation-reports/plans/{quote(plan['id'], safe='')}",
        query=q, token=token,
    )
    check(code == 200 and body.get("ok"), "get_plan OK")
    detail = body.get("data") or {}
    check(detail.get("plan", {}).get("id") == plan["id"], "plan.id match")
    executions = detail.get("executions") or []
    check(len(executions) == plan["executionCount"], "executions count match")
    if not executions:
        return 1
    exec0 = executions[0]
    print(f"    first exec: id={exec0['id']}, status={exec0['status']}, "
          f"cases={exec0['caseCount']}, dur={exec0['durationText']}")
    check(exec0["id"].count("-") == 1, "exec id format YYYYMMDD-HHMMSS")
    check("executionAt" in exec0 and len(exec0["executionAt"]) >= 10, "executionAt present")

    step("3. 单计划执行列表（仅摘要）")
    code, body, _ = call(
        "GET",
        f"/api/automation-reports/plans/{quote(plan['id'], safe='')}/executions",
        query=q, token=token,
    )
    check(code == 200 and body.get("ok"), "list_executions OK")
    only_exec = body.get("data") or []
    check(len(only_exec) == len(executions), "executions length match")

    step("4. 单次执行详情（含用例）")
    code, body, _ = call(
        "GET",
        f"/api/automation-reports/executions/{quote(plan['id'], safe='')}/{quote(exec0['id'], safe='')}",
        query=q, token=token,
    )
    check(code == 200 and body.get("ok"), "get_execution OK")
    exec_detail = body.get("data") or {}
    check(exec_detail.get("id") == exec0["id"], "exec id match")
    check(isinstance(exec_detail.get("cases"), list), "cases is list")
    if exec_detail["cases"]:
        c = exec_detail["cases"][0]
        check("status" in c and "name" in c, "case has status + name")

    step("5. 自封装 HTML 报告数据")
    code, body, _ = call(
        "GET",
        f"/api/automation-reports/executions/{quote(plan['id'], safe='')}/{quote(exec0['id'], safe='')}/custom-report",
        query=q, token=token,
    )
    check(code == 200 and body.get("ok"), "custom_report OK")
    cr = body.get("data") or {}
    check(cr.get("executionId") == exec0["id"], "custom report exec id match")
    check("passRate" in cr and "failRate" in cr, "passRate/failRate present")
    check("cases" in cr and isinstance(cr["cases"], list), "cases in custom report")

    step("6. 下载执行报告（zip）")
    code, blob, headers = call(
        "GET",
        f"/api/automation-reports/executions/{quote(plan['id'], safe='')}/{quote(exec0['id'], safe='')}/download",
        query=q, token=token, raw=True,
    )
    check(code == 200, "download HTTP 200")
    check(blob[:2] == b"PK", "downloaded blob is a ZIP (magic PK)")
    cd = headers.get("content-disposition", "")
    print(f"    Content-Disposition: {cd[:80]}")
    check("attachment" in cd, "attachment header present")

    step("7. 错误路径：未传 projectId")
    code, body, _ = call("GET", "/api/automation-reports/plans", token=token)
    check(code == 200 and body.get("ok") is False, "missing projectId -> ok:false")
    check("projectId" in (body.get("message") or "") or "必须" in (body.get("message") or ""), "biz error message present")

    step("8. 错误路径：plan_id 不存在")
    code, body, _ = call(
        "GET",
        "/api/automation-reports/plans/no-such-plan-xyz",
        query=q, token=token,
    )
    check(code == 200 and body.get("ok") is False, "missing plan -> ok:false")

    print()
    if failures:
        print(f"========== {len(failures)} FAILURE(S) ==========")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("========== ALL PASS ==========")
    return 0


if __name__ == "__main__":
    sys.exit(main())
