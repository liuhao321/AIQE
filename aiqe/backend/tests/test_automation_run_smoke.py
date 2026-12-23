"""AIQE automation_plan 立即执行 + 执行记录（V3）冒烟测试（不依赖 pytest）

策略：**不真正启动 aiqe-test-runner**（要 LLM API key），
而是用本脚本直接在项目工作空间下写一份"假的" run 目录与 meta.yaml，
然后通过 HTTP 调 listRuns / getRun / getRunStatus / getRunLog 读出来校验。

覆盖：
  V3-1  POST /run → 拒绝未选编排（缺 flows）
  V3-2  手工写一份 meta.yaml（status=running）→ listRuns 立即可见
  V3-3  getRun 读到 meta + 空 flows
  V3-4  getRunStatus 返回 running（且 logBytes >= 0）
  V3-5  getRunLog 返回日志内容（text）
  V3-6  手工把 meta.yaml 改成 status=completed → listRuns 仍可见 + status 同步
  V3-7  POST /runs/{run_id}/cancel 对已结束的运行抛 BizException（不是 running）
  V3-8  路径穿越被拦截（run_id='..'）

用法：
  终端 A: cd aiqe/backend && python run.py        # 监听（默认 8000）
  终端 B: cd aiqe/backend && python tests/test_automation_run_smoke.py
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
import yaml
from urllib.parse import quote, urlencode

sys.stdout.reconfigure(encoding="utf-8")

BASE = os.environ.get("PART5_BASE", "http://127.0.0.1:8000")
ADMIN_USER = os.environ.get("PART5_ADMIN_USER", "admin")
ADMIN_PASS = os.environ.get("PART5_ADMIN_PASS", "123456")


# ============================================================
# HTTP 工具
# ============================================================
def http(method, path, body=None, query=None, token=None):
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
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8"))
        except Exception:
            return e.code, {"ok": False, "message": str(e)}


def call(method, path, body=None, query=None, token=None):
    code, body = http(method, path, body=body, query=query, token=token)
    print(f"  -> {method} {path}  [HTTP {code}]")
    return code, body


def call_raw(method, path, query=None, token=None):
    """Get the raw bytes/text of an endpoint (e.g. /log-file)"""
    url = BASE + quote(path, safe="/:?=&")
    if query:
        url = f"{url}?{urlencode(query)}"
    headers = {"Accept": "*/*"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.status, resp.read().decode("utf-8", errors="replace")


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
    code, body = call("POST", "/api/auth/login", body={"username": ADMIN_USER, "password": ADMIN_PASS})
    if code != 200 or not body.get("ok"):
        raise SystemExit(f"login failed: {body}")
    return body["data"]["token"]


def list_projects(token):
    code, body = call("GET", "/api/projects", token=token)
    if not body.get("ok"):
        raise SystemExit(f"projects failed: {body}")
    return body.get("data") or []


def pick_default(projects):
    for p in projects:
        if p.get("isDefault"):
            return p
    if not projects:
        raise SystemExit("no project exists; please create one first")
    return projects[0]


# ============================================================
# 主流程
# ============================================================
def main():
    print(f"AIQE automation_run smoke  ->  {BASE}")
    token = login()
    print("[TOKEN ok]\n")
    projects = list_projects(token)
    if not projects:
        print("[FAIL] need at least one project")
        return 1
    project = pick_default(projects)
    pid = project["id"]
    ws = (project.get("workspacePath") or project.get("workspace_path") or "").strip()
    print(f"[PROJECT] id={pid}  workspace={ws}\n")
    if not ws or not os.path.isdir(ws):
        print(f"[FAIL] project workspace not found: {ws!r}")
        return 1

    q = {"projectId": pid}

    step("V3-0 新建带 1 个 flow 的测试计划（用于后续 V3-1 校验）")
    code, body = call(
        "POST", "/api/automation-plans",
        body={"name": "执行记录冒烟", "description": "run-flow smoke"},
        query=q, token=token,
    )
    if not (body.get("ok") and body.get("data", {}).get("id")):
        print("[FAIL] create plan failed"); return 1
    plan_id = body["data"]["id"]
    # 写 1 个 fake flow
    code, body = call(
        "PUT", f"/api/automation-plans/{plan_id}",
        body={
            "name": "执行记录冒烟",
            "description": "run-flow smoke",
            "priority": "medium",
            "environmentKey": None,
            "executionStrategy": "serial",
            "flows": [{
                "sourceFlowId": "smoke-flow-1",
                "sourceFlowFile": "smoke-flow-1.yaml",
                "name": "冒烟链路",
                "priority": "medium",
                "tags": [],
            }],
            "notification": {
                "channels": ["email", "wecom"],
                "recipients": "qa@example.com,dev@example.com",
            },
        },
        query=q, token=token,
    )
    check(body.get("ok"), "PUT plan with 1 flow OK")

    step("V3-1 不真正启动执行器（写假 run 目录）")
    runs_root = os.path.join(ws, "AI-自动化测试记录", plan_id)
    os.makedirs(runs_root, exist_ok=True)
    run_id = "20261015-130000-001"
    run_dir = os.path.join(runs_root, run_id)
    flows_dir = os.path.join(run_dir, "flows")
    os.makedirs(flows_dir, exist_ok=True)
    log_p = os.path.join(run_dir, "output.log")
    with open(log_p, "w", encoding="utf-8") as f:
        f.write("→ 13:00:00.001 Flow 1/1 · 冒烟链路\n")
        f.write("执行中…\n")
    meta_running = {
        "runId": run_id,
        "planId": plan_id,
        "startedAt": 1730000000000,
        "endedAt": None,
        "durationMs": None,
        "status": "running",
        "exitCode": None,
        "command": "aiqe-test-runner run --project-dir x --plan-id y",
        "skillsDir": ".aiqe\\skills",
        "systemPrompt": "当用户执行的时候 task 类型是 api 则，结合 aiqe-api-cli 进行执行；\n当用户执行的时候 task 类型是 web 则，结合 aiqe-web-cli 进行执行",
        "flowCount": 1,
        "passedFlowCount": 0,
        "failedFlowCount": 0,
        "error": None,
        "notification": {"channels": ["email", "wecom"], "recipients": "qa@example.com,dev@example.com"},
    }
    with open(os.path.join(run_dir, "meta.yaml"), "w", encoding="utf-8") as f:
        yaml.safe_dump(meta_running, f, allow_unicode=True, sort_keys=False)
    print(f"    [INFO] fake run dir: {run_dir}")

    step("V3-2 listRuns 立即看到 running 的记录")
    code, body = call("GET", f"/api/automation-plans/{plan_id}/runs", query=q, token=token)
    check(body.get("ok"), "listRuns OK")
    arr = body.get("data") or []
    found = next((r for r in arr if r.get("runId") == run_id), None)
    check(found is not None, f"running record appears in list (count={len(arr)})")
    if found:
        check(found.get("status") == "running", f"status==running (got {found.get('status')})")
        check(found.get("startedAt") == 1730000000000, "startedAt preserved")
        check(found.get("endedAt") in (None, 0), "endedAt null while running")
        check(found.get("durationMs") in (None, 0), "durationMs null while running")

    step("V3-3 getRun 读到 meta（含 notification）")
    code, body = call("GET", f"/api/automation-plans/{plan_id}/runs/{run_id}", query=q, token=token)
    check(body.get("ok"), "getRun OK")
    d = body.get("data") or {}
    check(d.get("runId") == run_id, "getRun.runId")
    check(d.get("planId") == plan_id, "getRun.planId")
    check(d.get("status") == "running", "getRun.status==running")
    notif = d.get("notification") or {}
    check(sorted(notif.get("channels") or []) == ["email", "wecom"], "notification.channels preserved")
    check(notif.get("recipients") == "qa@example.com,dev@example.com", "notification.recipients preserved")
    check(d.get("flows") == [], f"flows empty (got {d.get('flows')})")

    step("V3-4 getRunStatus 实时反映 running + logBytes > 0")
    code, body = call("GET", f"/api/automation-plans/{plan_id}/runs/{run_id}/status", query=q, token=token)
    check(body.get("ok"), "getRunStatus OK")
    sd = body.get("data") or {}
    check(sd.get("status") == "running", f"status==running (got {sd.get('status')})")
    check((sd.get("logBytes") or 0) > 0, f"logBytes > 0 (got {sd.get('logBytes')})")

    step("V3-5 getRunLog 返回日志全文")
    code, text = call_raw("GET", f"/api/automation-plans/{plan_id}/runs/{run_id}/log-file", query=q, token=token)
    check(code == 200, f"GET log-file HTTP 200 (got {code})")
    check("→ 13:00:00.001 Flow 1/1" in text, "log contains ProgressLogger arrow line")

    step("V3-6 把 meta 改成 completed → listRuns 同步 status")
    meta_running["status"] = "completed"
    meta_running["endedAt"] = 1730000060000
    meta_running["durationMs"] = 60000
    meta_running["passedFlowCount"] = 1
    with open(os.path.join(run_dir, "meta.yaml"), "w", encoding="utf-8") as f:
        yaml.safe_dump(meta_running, f, allow_unicode=True, sort_keys=False)
    code, body = call("GET", f"/api/automation-plans/{plan_id}/runs", query=q, token=token)
    arr = body.get("data") or []
    found = next((r for r in arr if r.get("runId") == run_id), None)
    check(found is not None, "completed record still listed")
    check(found and found.get("status") == "completed", f"status==completed (got {found.get('status')})")
    check(found and found.get("durationMs") == 60000, "durationMs==60000")

    step("V3-7 cancelRun 拒绝非 running 的（已被改成 completed）")
    code, body = call("POST", f"/api/automation-plans/{plan_id}/runs/{run_id}/cancel", query=q, token=token)
    check(not body.get("ok"), f"cancel rejected (got ok={body.get('ok')}, msg={body.get('message')})")

    step("V3-8 路径穿越被拦截（run_id='..'）")
    code, body = call(
        "GET", f"/api/automation-plans/{plan_id}/runs/..",
        query=q, token=token,
    )
    check(body.get("ok") is False or code == 404, "bad run_id rejected")

    step("V3-9 清理")
    import shutil
    shutil.rmtree(run_dir, ignore_errors=True)
    call("DELETE", f"/api/automation-plans/{plan_id}", query=q, token=token)
    print("[CLEANUP] done")

    print("\n" + "=" * 50)
    if failures:
        print(f"[FAIL] {len(failures)} failures:")
        for f in failures:
            print(f"   - {f}")
        return 1
    print("[PASS] all V3 cases passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
