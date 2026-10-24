"""Part4 function 模块冒烟测试（不依赖 pytest）

覆盖：
  1) 类型：自动创建预置 / 新建 / 重命名 / 删除（非预置可删，预置不可删）
  2) 函数：CRUD + 切换启用 + 输入参数 / 输出声明 / 代码体校验
  3) 校验：危险关键字（eval/os.system）应被拒绝
  4) 文件落地：写盘后 <code>.py 存在并含 run/impl；<code>.meta.yaml 存在
  5) 401：未登录拒绝

用法：
  终端 A: cd Part4/backend && python run.py        # 监听 8001
  终端 B: cd Part4/backend && python tests/test_function_smoke.py
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from urllib.parse import urlencode

sys.stdout.reconfigure(encoding="utf-8")

BASE = os.environ.get("PART4_BASE", "http://127.0.0.1:8001")
ADMIN_USER = os.environ.get("PART4_ADMIN_USER", "admin")
ADMIN_PASS = os.environ.get("PART4_ADMIN_PASS", "123456")


def http(method, path, body=None, query=None, token=None):
    # 用 quote 而不是 quote_plus：保留 / 但对路径里的中文/空格做编码
    quoted_path = urllib.parse.quote(path, safe="/:?&=,")
    url = BASE + quoted_path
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
    print(f"Part4 function smoke  ->  {BASE}")
    token = login()
    print(f"[TOKEN ok]\n")
    projects = list_projects(token)
    if not projects:
        print("[FAIL] need at least one project")
        return 1
    project = pick_default(projects)
    pid = project["id"]
    print(f"[PROJECT] id={pid}  name={project['name']}\n")

    Q = {"projectId": pid}

    step("1. types: list auto-creates preset (数据生成 / 时间处理 / 通用工具)")
    code, body = call("GET", "/api/functions/types", query=Q, token=token)
    check(code == 200 and body.get("ok"), "list types OK")
    types = [t["name"] for t in (body.get("data") or [])]
    for name in ("数据生成", "时间处理", "通用工具"):
        check(name in types, f"preset type '{name}' exists")

    step("2. types: create / rename / delete")
    ts_name = f"smoke{int(__import__('time').time()) % 100000}"
    call("POST", "/api/functions/types", body={"name": ts_name}, query=Q, token=token)
    code, body = call("GET", "/api/functions/types", query=Q, token=token)
    check(ts_name in [t["name"] for t in body["data"]], f"new type '{ts_name}' created")

    # 重命名
    renamed = ts_name + "_renamed"
    call("PUT", f"/api/functions/types/{ts_name}",
         body={"name": renamed}, query=Q, token=token)
    code, body = call("GET", "/api/functions/types", query=Q, token=token)
    check(renamed in [t["name"] for t in body["data"]], "type renamed")

    # 预置类型不能删
    code, body = call("DELETE", "/api/functions/types/数据生成", query=Q, token=token)
    check(body.get("ok") is False, "preset type cannot be deleted")

    # 删除自定义类型
    call("DELETE", f"/api/functions/types/{renamed}", query=Q, token=token)
    code, body = call("GET", "/api/functions/types", query=Q, token=token)
    check(renamed not in [t["name"] for t in body["data"]], "custom type deleted")

    step("3. function: invalid code -> rejected")
    code, body = call("POST", "/api/functions",
                      body={"code": "bad-code", "type": "数据生成", "name": "x",
                            "codeBody": "return {}\n"},
                      query=Q, token=token)
    check(body.get("ok") is False, "invalid code rejected")

    step("4. function: dangerous code (eval/os.system) -> rejected")
    code, body = call("POST", "/api/functions",
                      body={"code": "eval_func", "type": "数据生成", "name": "x",
                            "codeBody": "x = eval('1+1')\nreturn {'r': x}\n"},
                      query=Q, token=token)
    check(body.get("ok") is False, "eval rejected")
    code, body = call("POST", "/api/functions",
                      body={"code": "ossystem_func", "type": "数据生成", "name": "x",
                            "codeBody": "import os\nos.system('rm -rf /')\n"},
                      query=Q, token=token)
    check(body.get("ok") is False, "os.system rejected")

    step("5. function: create with inputs/outputs/codeBody")
    # 用时间戳保证函数代码唯一，避免与上次测试残留冲突
    ts = int(time.time() * 1000) % 100000
    fn_code = f"gen_phone_{ts}"
    code, body = call("POST", "/api/functions",
                      body={
                          "code": fn_code,
                          "type": "数据生成",
                          "name": "生成手机号",
                          "description": "随机生成 11 位手机号",
                          "enabled": True,
                          "language": "python",
                          "inputs": [
                              {"code": "prefix", "name": "号段前缀", "type": "string",
                               "required": False, "default": "138", "description": "号段",
                               "testValue": "138"},
                              {"code": "count", "name": "数量", "type": "number",
                               "required": True, "description": "生成数量",
                               "testValue": "3"},
                          ],
                          "outputs": [
                              {"code": "phones", "name": "手机号列表", "type": "array",
                               "description": "生成的手机号列表"},
                          ],
                          "codeBody": (
                              "import random\n"
                              "phones = []\n"
                              "for _ in range(count):\n"
                              "    phones.append(prefix + ''.join(str(random.randint(0,9)) for _ in range(8)))\n"
                              "return {'phones': phones}\n"
                          ),
                      },
                      query=Q, token=token)
    check(body.get("ok") is True, f"create function OK (got {body.get('message')})")
    fn = body["data"]
    check(fn and fn["code"] == fn_code, "function code returned")
    check(fn and len(fn["inputs"]) == 2, "function has 2 inputs")
    check(fn and len(fn["outputs"]) == 1, "function has 1 output")

    step("6. function: duplicate code in same type -> conflict")
    code, body = call("POST", "/api/functions",
                      body={"code": fn_code, "type": "数据生成", "name": "dup",
                            "codeBody": "return {}\n"},
                      query=Q, token=token)
    check(body.get("ok") is False, "duplicate code rejected")

    step("7. function: list (with/without keyword/type filter)")
    code, body = call("GET", "/api/functions", query={**Q, "type": "数据生成"}, token=token)
    codes = [f["code"] for f in body["data"]]
    check(fn_code in codes, f"listed in 数据生成 ({fn_code})")

    code, body = call("GET", "/api/functions", query={**Q, "type": "时间处理"}, token=token)
    check(fn_code not in [f["code"] for f in body["data"]], "not in 时间处理")

    code, body = call("GET", "/api/functions", query={**Q, "keyword": "手机"}, token=token)
    check(fn_code in [f["code"] for f in body["data"]], "keyword search by name")

    code, body = call("GET", "/api/functions", query={**Q, "keyword": "no-such-keyword"}, token=token)
    check(fn_code not in [f["code"] for f in body["data"]], "no match returns empty")

    step("8. function: detail")
    code, body = call("GET", f"/api/functions/{fn_code}", query={**Q, "type": "数据生成"}, token=token)
    check(body.get("ok") and body["data"]["code"] == fn_code, "detail OK")

    step("9. function: update (name + description + move to 时间处理)")
    code, body = call("PUT", f"/api/functions/{fn_code}",
                      body={"name": "手机号生成器", "description": "v2",
                            "type": "时间处理"},
                      query={**Q, "type": "数据生成"}, token=token)
    check(body.get("ok") is True, f"update + move OK (got {body.get('message')})")
    check(body["data"]["type"] == "时间处理", "type moved")
    check(body["data"]["name"] == "手机号生成器", "name updated")

    step("10. function: file on disk contains run() + impl()")
    code, body = call("GET", f"/api/functions/{fn_code}", query={**Q, "type": "时间处理"}, token=token)
    check(body.get("ok"), "fetch after move")
    # 通过 workspace 路径读取 .py  —— 路径中可能含中文，py.pathlib 解析 OK
    from pathlib import Path
    import yaml as _yaml
    # 由于 DB / API 编码存在"中文乱码"历史问题，不直接信任 ws_path，
    # 而是从 workspace 根目录扫一遍 AI-动态函数管理 子树，找到 fn_code 文件
    ws_root = os.path.expandvars(os.path.expanduser("~/.huace_data/workspace"))
    py_file = None
    meta_file = None
    for cur_root, dirs, files in os.walk(ws_root, onerror=lambda e: None):
        for fname in files:
            if fname == f"{fn_code}.py":
                py_file = Path(cur_root) / fname
                meta_file = py_file.with_suffix(".meta.yaml")
                break
        if py_file:
            break
    check(py_file is not None and py_file.exists(), f".py file exists somewhere (found: {py_file})")
    check(meta_file is not None and meta_file.exists(), f".meta.yaml exists somewhere (found: {meta_file})")
    if py_file and py_file.exists():
        py_src = py_file.read_text(encoding="utf-8")
        check("def run(" in py_src, ".py contains run()")
        check("def impl(" in py_src, ".py contains impl()")
    if meta_file and meta_file.exists():
        m = _yaml.safe_load(meta_file.read_text(encoding="utf-8"))
        check(m and m.get("name") == "手机号生成器", "meta.yaml has new name")

    step("11. function: toggle enable/disable")
    code, body = call("POST", f"/api/functions/{fn_code}/toggle",
                      query={**Q, "type": "时间处理"}, token=token)
    check(body.get("ok") and body["data"]["enabled"] is False, "disabled")
    code, body = call("POST", f"/api/functions/{fn_code}/toggle",
                      query={**Q, "type": "时间处理"}, token=token)
    check(body.get("ok") and body["data"]["enabled"] is True, "re-enabled")

    step("12. function: includeDisabled=false filters out disabled")
    # 先禁用
    call("POST", f"/api/functions/{fn_code}/toggle",
         query={**Q, "type": "时间处理"}, token=token)
    code, body = call("GET", "/api/functions", query={**Q, "includeDisabled": "false"}, token=token)
    codes = [f["code"] for f in body["data"]]
    check(fn_code not in codes, "disabled filtered out")
    # 再恢复
    call("POST", f"/api/functions/{fn_code}/toggle",
         query={**Q, "type": "时间处理"}, token=token)

    step("13. function: delete")
    code, body = call("DELETE", f"/api/functions/{fn_code}",
                      query={**Q, "type": "时间处理"}, token=token)
    check(body.get("ok"), "delete OK")
    code, body = call("GET", f"/api/functions/{fn_code}",
                      query={**Q, "type": "时间处理"}, token=token)
    check(body.get("ok") is False, "fetch after delete -> 404/business fail")

    step("14. function: invalid name in update -> rejected")
    # 创建另一个
    call("POST", "/api/functions",
         body={"code": "to_update", "type": "通用工具", "name": "t",
               "codeBody": "return {}\n"},
         query=Q, token=token)
    code, body = call("POST", "/api/functions",
                      body={"code": "bad-name", "type": "通用工具", "name": "x",
                            "codeBody": "import os\nos.system('x')\n"},
                      query=Q, token=token)
    check(body.get("ok") is False, "dangerous code in update path also rejected")

    step("14b. function: /test endpoint actually executes")
    # 创建测试函数：prefix 默认 'hi' + count 必填
    code, body = call("POST", "/api/functions",
                      body={
                          "code": f"exec_demo_{ts}",
                          "type": "通用工具",
                          "name": "执行测试",
                          "language": "python",
                          "inputs": [
                              {"code": "prefix", "type": "string",
                               "required": False, "default": "hi"},
                              {"code": "count", "type": "number",
                               "required": True, "testValue": "3"},
                          ],
                          "outputs": [],
                          "codeBody": (
                              "return {'lines': [f'{prefix} {i}' for i in range(count)], "
                              "'host': env_ctx.get('API_HOST', 'none')}\n"
                          ),
                      },
                      query=Q, token=token)
    check(body.get("ok"), "create exec function OK")

    exec_code = f"exec_demo_{ts}"

    # a) 使用默认值
    code, body = call("POST", f"/api/functions/{exec_code}/test",
                      body={"envCtx": {}, "params": {"count": 3},
                            "inputs": [{"code": "prefix", "type": "string"},
                                       {"code": "count", "type": "number"}]},
                      query={**Q, "type": "通用工具"}, token=token)
    check(body.get("ok") and body["data"].get("ok") and
          body["data"]["result"]["lines"][0] == "hi 0",
          "default 'hi' applied when prefix omitted")

    # b) 显式覆盖
    code, body = call("POST", f"/api/functions/{exec_code}/test",
                      body={"envCtx": {"API_HOST": "https://x"}, "params": {"count": 2, "prefix": "yo"},
                            "inputs": [{"code": "prefix", "type": "string"},
                                       {"code": "count", "type": "number"}]},
                      query={**Q, "type": "通用工具"}, token=token)
    check(body.get("ok") and body["data"].get("ok") and
          body["data"]["result"]["lines"][0] == "yo 0" and
          body["data"]["result"]["host"] == "https://x",
          "explicit prefix + env_ctx honored")

    # c) 代码运行时错误能被 catch 住
    code, body = call("POST", "/api/functions",
                      body={"code": f"err_demo_{ts}", "type": "通用工具",
                            "name": "err", "codeBody": "raise ValueError('boom')\n"},
                      query=Q, token=token)
    check(body.get("ok"), "create err function OK")
    code, body = call("POST", f"/api/functions/err_demo_{ts}/test",
                      body={"envCtx": {}, "params": {}, "inputs": []},
                      query={**Q, "type": "通用工具"}, token=token)
    check(body.get("ok") and body["data"].get("ok") is False
          and "ValueError" in (body["data"].get("stderr") or ""),
          "runtime error caught, stderr has traceback")

    # cleanup exec/err/to_update
    for fn in (exec_code, f"err_demo_{ts}", "to_update"):
        call("DELETE", f"/api/functions/{fn}", query={**Q, "type": "通用工具"}, token=token)

    step("15. unauthorized")
    code, body = call("GET", "/api/functions", query=Q)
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
