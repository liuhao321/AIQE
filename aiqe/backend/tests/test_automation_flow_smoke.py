"""Part5 automation_flow 冒烟测试（不依赖 pytest）

注：本脚本用 admin/123456 登录拿 token，所有数据落在
  PART5_WORKSPACE_ROOT/AI-自动化测试编排/{uuid}.yaml
不写共享 aiqe_project 表，只读 projects 拿 workspace_path。

用法：
  终端 A: cd Part5/backend && python run.py        # 监听 8003
  终端 B: cd Part5/backend && python tests/test_automation_flow_smoke.py
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from urllib.parse import urlencode

sys.stdout.reconfigure(encoding="utf-8")

BASE = os.environ.get("PART5_BASE", "http://127.0.0.1:8003")
ADMIN_USER = os.environ.get("PART5_ADMIN_USER", "admin")
ADMIN_PASS = os.environ.get("PART5_ADMIN_PASS", "123456")


def http(method, path, body=None, query=None, token=None):
    url = BASE + path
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
    print(f"Part5 automation-flow smoke  ->  {BASE}")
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

    step("1. 初始列表（清空既有 .yaml 后）")
    # 先用 list 拿到已有的 id，逐个删掉，保证初始干净（不影响 aiqe_project DB）
    code, body = call("GET", "/api/automation-flows", query=q, token=token)
    check(code == 200 and body.get("ok"), "list OK")
    initial = body.get("data") or []
    for f in initial:
        call("DELETE", f"/api/automation-flows/{f['id']}", query=q, token=token)
    code, body = call("GET", "/api/automation-flows", query=q, token=token)
    check((body.get("data") or []) == [], "list now empty")

    step("2. 新建空编排")
    code, body = call(
        "POST", "/api/automation-flows",
        body={"name": "登录冒烟", "description": "示例说明"},
        query=q, token=token,
    )
    check(body.get("ok") and body.get("data", {}).get("id"), "create OK + id returned")
    fid = body["data"]["id"]
    check(re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        fid,
    ) is not None, f"id is uuid v4 ({fid})")
    check(body["data"].get("nodeCount") == 0, "nodeCount == 0")
    check(body["data"].get("name") == "登录冒烟", "name echoed")

    step("3. 列表现在有 1 项")
    code, body = call("GET", "/api/automation-flows", query=q, token=token)
    arr = body.get("data") or []
    check(len(arr) == 1 and arr[0]["id"] == fid, "list has 1 row, id matches")

    step("4. 详情读 YAML 字段")
    code, body = call("GET", f"/api/automation-flows/{fid}", query=q, token=token)
    d = body.get("data") or {}
    check(d.get("name") == "登录冒烟", "detail.name")
    check(d.get("description") == "示例说明", "detail.description")
    check(d.get("priority") in ("medium", None) or d.get("priority") == "medium", "detail.priority == medium")
    check(d.get("case_flows") == [] or d.get("case_flows") is None, "detail.case_flows empty")

    step("5. 复制")
    code, body = call("POST", f"/api/automation-flows/{fid}/duplicate", query=q, token=token)
    check(body.get("ok") and body.get("data", {}).get("id"), "duplicate OK")
    fid2 = body["data"]["id"]
    check(fid2 != fid, "duplicate id is new uuid")
    check(body["data"]["name"].endswith("-副本"), "duplicate name endswith -副本")

    step("6. 列表有 2 项")
    code, body = call("GET", "/api/automation-flows", query=q, token=token)
    arr = body.get("data") or []
    check(len(arr) == 2, f"list has 2 rows (got {len(arr)})")

    step("7. 删除 1 个")
    code, body = call("DELETE", f"/api/automation-flows/{fid2}", query=q, token=token)
    check(body.get("ok"), "delete OK")
    code, body = call("GET", "/api/automation-flows", query=q, token=token)
    arr = body.get("data") or []
    check(len(arr) == 1 and arr[0]["id"] == fid, "list back to 1 row")

    step("8. 删除剩下的")
    call("DELETE", f"/api/automation-flows/{fid}", query=q, token=token)
    code, body = call("GET", "/api/automation-flows", query=q, token=token)
    check((body.get("data") or []) == [], "list empty again")

    step("9. 未授权请求被拦截")
    code, body = call("GET", "/api/automation-flows", query=q)
    check(code == 401, f"no-token -> 401 (got {code})")

    step("10. 无效 id（路径穿越防护）")
    code, body = call("GET", "/api/automation-flows/..", query=q, token=token)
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
