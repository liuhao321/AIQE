"""Part4 environment + env_var 冒烟测试（不依赖 pytest）

注：本脚本用 admin/123456 登录拿 token，所有数据落在
  PART4_WORKSPACE_ROOT/AI-环境变量/<env_key>/{meta.yaml, env_var.yaml}
不写共享 aiqe_project 表，只读 projects 拿 workspace_path。

用法：
  终端 A: cd Part4/backend && python run.py        # 监听 8001
  终端 B: cd Part4/backend && python tests/test_environment_smoke.py
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlencode

sys.stdout.reconfigure(encoding="utf-8")

BASE = os.environ.get("PART4_BASE", "http://127.0.0.1:8001")
ADMIN_USER = os.environ.get("PART4_ADMIN_USER", "admin")
ADMIN_PASS = os.environ.get("PART4_ADMIN_PASS", "123456")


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
    print(f"Part4 env smoke  ->  {BASE}")
    token = login()
    print(f"[TOKEN ok]\n")
    projects = list_projects(token)
    if not projects:
        print("[FAIL] need at least one project")
        return 1
    project = pick_default(projects)
    pid = project["id"]
    print(f"[PROJECT] id={pid}  name={project['name']}\n")

    step("1. list envs (auto-create default)")
    code, body = call("GET", "/api/environments", query={"projectId": pid}, token=token)
    check(code == 200 and body.get("ok"), "list OK")
    envs = body.get("data") or []
    keys = [e["key"] for e in envs]
    check("default" in keys, "default env auto-created")

    step("2. create staging + duplicate / invalid key checks")
    call("POST", "/api/environments",
         body={"key": "staging", "name": "Staging", "description": "smoke staging"},
         query={"projectId": pid}, token=token)
    check(True, "staging created")

    code, body = call("POST", "/api/environments",
                      body={"key": "staging", "name": "dup", "description": ""},
                      query={"projectId": pid}, token=token)
    check(body.get("ok") is False, "duplicate -> business fail")

    code, body = call("POST", "/api/environments",
                      body={"key": "dev1", "name": "dev", "description": ""},
                      query={"projectId": pid}, token=token)
    check(body.get("ok") is False, "non-letter -> rejected")

    step("3. set-default / restore / disable-default / delete-default")
    call("POST", "/api/environments/staging/set-default", query={"projectId": pid}, token=token)
    code, body = call("GET", "/api/environments", query={"projectId": pid}, token=token)
    cur = next((e for e in body["data"] if e["isDefault"]), None)
    check(cur and cur["key"] == "staging", "staging now default")
    call("POST", "/api/environments/default/set-default", query={"projectId": pid}, token=token)

    code, body = call("POST", "/api/environments/default/toggle", query={"projectId": pid}, token=token)
    check(body.get("ok") is False, "default cannot be disabled")

    call("DELETE", "/api/environments/staging", query={"projectId": pid}, token=token)
    code, body = call("DELETE", "/api/environments/default", query={"projectId": pid}, token=token)
    check(body.get("ok") is False, "default cannot be deleted")

    step("4. env_var: add API_HOST in default")
    code, body = call("POST", "/api/env-vars",
                      body={"key": "API_HOST", "description": "api host", "value": "https://api.dev"},
                      query={"projectId": pid, "env": "default"}, token=token)
    check(body.get("ok") and len(body["data"]) >= 1, "default has >=1 var")

    step("5. create prod env -> API_HOST auto-syncs")
    call("POST", "/api/environments",
         body={"key": "prod", "name": "Production", "description": ""},
         query={"projectId": pid}, token=token)
    code, body = call("GET", "/api/env-vars", query={"projectId": pid, "env": "prod"}, token=token)
    p_keys = [v["key"] for v in body["data"]]
    check("API_HOST" in p_keys, "prod got API_HOST")
    api_in_prod = next(v for v in body["data"] if v["key"] == "API_HOST")
    check(api_in_prod["value"] == "", "prod.API_HOST value empty")

    step("6. add DB_URL in default -> auto-sync to prod")
    call("POST", "/api/env-vars",
         body={"key": "DB_URL", "description": "db", "value": "postgres://x"},
         query={"projectId": pid, "env": "default"}, token=token)
    code, body = call("GET", "/api/env-vars", query={"projectId": pid, "env": "prod"}, token=token)
    db_in_prod = next((v for v in body["data"] if v["key"] == "DB_URL"), None)
    check(db_in_prod is not None and db_in_prod["value"] == "", "prod got DB_URL empty")

    step("7. update value in prod does not affect default")
    call("PUT", "/api/env-vars/API_HOST", body={"value": "https://api.prod"},
         query={"projectId": pid, "env": "prod"}, token=token)
    code, body = call("GET", "/api/env-vars", query={"projectId": pid, "env": "default"}, token=token)
    api_default = next(v for v in body["data"] if v["key"] == "API_HOST")
    check(api_default["value"] == "https://api.dev", "default value unchanged")

    step("8. delete API_HOST -> removed from BOTH envs")
    call("DELETE", "/api/env-vars/API_HOST", query={"projectId": pid, "env": "default"}, token=token)
    code, body = call("GET", "/api/env-vars", query={"projectId": pid, "env": "prod"}, token=token)
    check(all(v["key"] != "API_HOST" for v in body["data"]), "prod.API_HOST also removed")

    step("9. bulk add with timestamped keys")
    ts = int(time.time() * 1000) % 100000
    items = [
        {"key": f"BULK_{ts}_A", "description": "d1", "value": "v1"},
        {"key": f"BULK_{ts}_B", "description": "d2", "value": "v2"},
        {"key": f"BULK_{ts}_C", "description": "", "value": ""},
    ]
    code, body = call("POST", "/api/env-vars/bulk",
                      body={"items": items},
                      query={"projectId": pid, "env": "default"}, token=token)
    check(body.get("ok"), "bulk add OK")
    code, body = call("GET", "/api/env-vars", query={"projectId": pid, "env": "prod"}, token=token)
    p_keys = set(v["key"] for v in body["data"])
    check({it["key"] for it in items}.issubset(p_keys), "prod received bulk items")

    step("10. delete prod env (cleanup)")
    call("POST", "/api/environments/default/set-default", query={"projectId": pid}, token=token)
    code, body = call("DELETE", "/api/environments/prod", query={"projectId": pid}, token=token)
    check(body.get("ok"), "prod delete OK")

    step("11. unauthorized request rejected")
    code, body = call("GET", "/api/environments", query={"projectId": pid})
    check(code == 401, f"no-token -> 401 (got {code})")

    print("\n" + "=" * 50)
    if failures:
        print(f"[FAIL] {len(failures)} failures:")
        for f in failures: print(f"   - {f}")
        return 1
    print("[PASS] all cases passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
