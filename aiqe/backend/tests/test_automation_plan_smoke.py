"""AIQE automation_plan 冒烟测试（不依赖 pytest）

注：本脚本用 admin/123456 登录拿 token，所有数据落在
  PART5_WORKSPACE_ROOT/AI-自动化测试计划/plan-YYYYMMDD-HHMMSS-{slug}/meta.yaml
不写共享 aiqe_project 表，只读 projects 拿 workspace_path。

用法：
  终端 A: cd aiqe/backend && python run.py        # 监听 8003（或 .env 端口）
  终端 B: cd aiqe/backend && python tests/test_automation_plan_smoke.py
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from urllib.parse import quote, urlencode

sys.stdout.reconfigure(encoding="utf-8")

BASE = os.environ.get("PART5_BASE", "http://127.0.0.1:8003")
ADMIN_USER = os.environ.get("PART5_ADMIN_USER", "admin")
ADMIN_PASS = os.environ.get("PART5_ADMIN_PASS", "123456")


def http(method, path, body=None, query=None, token=None):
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


def main():
    print(f"AIQE automation-plan smoke  ->  {BASE}")
    token = login()
    print(f"[TOKEN ok]\n")
    projects = list_projects(token)
    if not projects:
        print("[FAIL] need at least one project")
        return 1
    project = pick_default(projects)
    pid = project["id"]
    print(f"[PROJECT] id={pid}  name={project['name']}\n")

    q = {"projectId": pid}

    step("1. 初始列表（清空既有计划后）")
    code, body = call("GET", "/api/automation-plans", query=q, token=token)
    check(code == 200 and body.get("ok"), "list OK")
    initial = body.get("data") or []
    for p in initial:
        call("DELETE", f"/api/automation-plans/{p['id']}", query=q, token=token)
    code, body = call("GET", "/api/automation-plans", query=q, token=token)
    check((body.get("data") or []) == [], "list now empty")

    step("2. 新建空计划")
    code, body = call(
        "POST", "/api/automation-plans",
        body={"name": "登录冒烟", "description": "示例说明"},
        query=q, token=token,
    )
    check(body.get("ok") and body.get("data", {}).get("id"), "create OK + id returned")
    pid1 = body["data"]["id"]
    # V2：id == 目录名 = plan-YYYYMMDD-HHMMSS-{slug}
    check(pid1.startswith("plan-") and "登录冒烟" in pid1, f"id is dir name ({pid1})")
    check(body["data"].get("priority") == "medium", "default priority == medium")
    check(body["data"].get("flowCount") == 0, "flowCount == 0")
    check(body["data"].get("name") == "登录冒烟", "name echoed")
    check(body["data"].get("environmentKey") is None, "environmentKey is null (V1)")

    step("3. 列表现在有 1 项")
    code, body = call("GET", "/api/automation-plans", query=q, token=token)
    arr = body.get("data") or []
    check(len(arr) == 1 and arr[0]["id"] == pid1, "list has 1 row, id matches")

    step("4. 详情读 YAML 字段")
    code, body = call("GET", f"/api/automation-plans/{pid1}", query=q, token=token)
    d = body.get("data") or {}
    check(d.get("name") == "登录冒烟", "detail.name")
    check(d.get("description") == "示例说明", "detail.description")
    check(d.get("priority") == "medium", "detail.priority == medium")
    check(d.get("flows") == [], "detail.flows empty")
    check(d.get("environmentKey") is None, "detail.environmentKey null")
    check(d.get("executionStrategy") == "serial", "detail.executionStrategy == serial")
    check(d.get("notification") is None, "detail.notification null (V1 default)")
    check(d.get("flowCount") == 0, "detail.flowCount == 0")
    check(d.get("created_at", "") != "", "detail.created_at present")
    check(d.get("updatedAt", 0) > 0, "detail.updatedAt > 0")

    step("5. 复制")
    code, body = call("POST", f"/api/automation-plans/{pid1}/duplicate", query=q, token=token)
    check(body.get("ok") and body.get("data", {}).get("id"), "duplicate OK")
    pid2 = body["data"]["id"]
    check(pid2 != pid1, "duplicate id is new dir name")
    check(body["data"]["name"].endswith("-副本"), "duplicate name endswith -副本")

    step("6. 列表有 2 项")
    code, body = call("GET", "/api/automation-plans", query=q, token=token)
    arr = body.get("data") or []
    check(len(arr) == 2, f"list has 2 rows (got {len(arr)})")

    step("7. 编辑（覆盖所有字段，对齐 Phase1 字段名）")
    code, body = call(
        "PUT", f"/api/automation-plans/{pid1}",
        body={
            "name": "登录冒烟 v2",
            "description": "改后的说明",
            "priority": "high",
            "environmentKey": "staging",
            "executionStrategy": "parallel",
            "flows": [
                {
                    "sourceFlowId": "fake-flow-1",
                    "sourceFlowFile": "fake-flow-1.yaml",
                    "name": "登录链路",
                    "priority": "high",
                    "tags": ["冒烟", "主流程"],
                },
                {
                    "sourceFlowId": "fake-flow-2",
                    "sourceFlowFile": "fake-flow-2.yaml",
                    "name": "支付链路",
                    "priority": "medium",
                    "tags": [],
                },
            ],
            "notification": {
                "channels": ["email", "wecom"],
                "recipients": "qa@example.com,dev@example.com",
            },
        },
        query=q, token=token,
    )
    check(body.get("ok"), "update OK")
    check(body["data"]["name"] == "登录冒烟 v2", "update.name echoed")
    check(body["data"]["priority"] == "high", "update.priority echoed")
    # 详情里确认所有字段持久化
    code, body = call("GET", f"/api/automation-plans/{pid1}", query=q, token=token)
    d = body.get("data") or {}
    check(d.get("name") == "登录冒烟 v2", "detail.name after update")
    check(d.get("description") == "改后的说明", "detail.description after update")
    check(d.get("priority") == "high", "detail.priority after update")
    check(d.get("environmentKey") == "staging", "detail.environmentKey == staging")
    check(d.get("executionStrategy") == "parallel", "detail.executionStrategy == parallel")
    flows = d.get("flows") or []
    check(len(flows) == 2, f"detail.flows has 2 items (got {len(flows)})")
    check(flows[0].get("sourceFlowId") == "fake-flow-1", "detail.flows[0].sourceFlowId")
    check(flows[0].get("sourceFlowFile") == "fake-flow-1.yaml", "detail.flows[0].sourceFlowFile")
    check(flows[0].get("name") == "登录链路", "detail.flows[0].name")
    check(flows[0].get("priority") == "high", "detail.flows[0].priority == high")
    check(flows[0].get("tags") == ["冒烟", "主流程"], "detail.flows[0].tags")
    check(flows[1].get("sourceFlowId") == "fake-flow-2", "detail.flows[1].sourceFlowId")
    check(flows[1].get("tags") == [], "detail.flows[1].tags empty")
    notif = d.get("notification") or {}
    chans = sorted(notif.get("channels") or [])
    check(chans == ["email", "wecom"], f"detail.notification.channels (got {chans})")
    check(notif.get("recipients") == "qa@example.com,dev@example.com", "detail.notification.recipients")
    check(d.get("created_at", "") != "", "detail.created_at preserved")

    step("8. 删除 1 个")
    code, body = call("DELETE", f"/api/automation-plans/{pid2}", query=q, token=token)
    check(body.get("ok"), "delete OK")
    code, body = call("GET", "/api/automation-plans", query=q, token=token)
    arr = body.get("data") or []
    check(len(arr) == 1 and arr[0]["id"] == pid1, "list back to 1 row")

    step("9. 删除剩下的")
    call("DELETE", f"/api/automation-plans/{pid1}", query=q, token=token)
    code, body = call("GET", "/api/automation-plans", query=q, token=token)
    check((body.get("data") or []) == [], "list empty again")

    step("10. 未授权请求被拦截")
    code, body = call("GET", "/api/automation-plans", query=q)
    check(code == 401, f"no-token -> 401 (got {code})")

    step("11. 无效 id（路径穿越防护）")
    code, body = call("GET", "/api/automation-plans/..", query=q, token=token)
    check(body.get("ok") is False or code == 404, "bad id rejected")

    print("\n" + "=" * 50)
    if failures:
        print(f"[FAIL] {len(failures)} failures:")
        for f in failures:
            print(f"   - {f}")
        return 1
    print("[PASS] all cases passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())