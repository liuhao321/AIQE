"""Run with python -m scripts.studio_worker --help from the backend directory."""
import argparse
import getpass
import os
import threading
import time
from urllib.parse import urlsplit
import httpx
from app.modules.studio.engine import execute, origin, StepError


def main():
    p = argparse.ArgumentParser(description="AIQE 项目调度与桌面执行节点")
    p.add_argument("--server", default="http://127.0.0.1:8196")
    p.add_argument("--project", required=True)
    p.add_argument("--node", help="项目执行节点编号")
    p.add_argument("--scheduler", action="store_true")
    p.add_argument("--once", action="store_true")
    p.add_argument("--capture", action="store_true", help="允许回传本轮首张失败截图，需项目同时启用")
    p.add_argument("--username", help="交互登录平台，密码仅本次使用")
    p.add_argument("--allow", action="append", default=[], help="允许访问的测试站点，可重复")
    p.add_argument("--appium")
    p.add_argument("--udid")
    p.add_argument("--package")
    args = p.parse_args()
    server = urlsplit(args.server)
    if not args.node and not args.scheduler:
        p.error("请选择节点或调度模式")
    if server.scheme != "https" and server.hostname not in ("localhost", "127.0.0.1", "::1"):
        p.error("远程平台必须使用 HTTPS")
    allowed = {origin(url) for url in args.allow}
    if args.username:
        with httpx.Client(trust_env=False, timeout=15) as auth:
            login = auth.post(
                args.server.rstrip("/") + "/api/auth/login",
                json={"username": args.username, "password": getpass.getpass("平台密码 ")},
            ).json()
            if not login.get("ok"):
                raise SystemExit("登录失败，请确认账号状态")
            token = login["data"]["token"]
    else:
        token = os.getenv("AIQE_WORKER_TOKEN") or getpass.getpass("平台个人登录令牌（仅本次使用） ")
    root = args.server.rstrip("/") + "/api/studio/" + args.project
    device = dict(url=args.appium, udid=args.udid, package=args.package)
    with httpx.Client(headers={"Authorization": "Bearer " + token}, timeout=20, trust_env=False) as client:

        def post(path, data=None):
            response = client.post(root + path, json=data)
            response.raise_for_status()
            payload = response.json()
            if not payload["ok"]:
                raise RuntimeError(payload["message"])
            return payload.get("data")

        def work():
            prefix = "/workers/" + args.node
            job = post(prefix + "/pull")
            if not job:
                return
            plan = job["plan"]
            plan["failureCapture"] = args.capture and plan.get("failureCapture", False)
            receipt = dict(id=job["id"], lease=job["lease"])
            done = threading.Event()
            cancelled = threading.Event()

            def pulse():
                while not done.wait(10):
                    try:
                        if post(prefix + "/heartbeat", receipt):
                            continue
                    except Exception:
                        pass
                    cancelled.set()
                    break

            thread = threading.Thread(target=pulse, daemon=True)
            thread.start()
            try:
                if plan["base"] and origin(plan["base"]) not in allowed:
                    raise StepError("该桌面节点未授权此站点")
                selected = device.copy()
                if bound := plan.get("androidDevice"):
                    if device["udid"] != bound["serial"]:
                        raise StepError("节点 --udid 与项目绑定的设备不符")
                    if bound["package"]:
                        selected["package"] = bound["package"]
                receipt["result"] = execute(
                    plan, job["variables"], selected, alive=lambda: not cancelled.is_set()
                )
            except Exception as exc:
                receipt["problem"] = str(exc)[:150] if isinstance(exc, StepError) else type(exc).__name__
            finally:
                done.set()
                thread.join()
            if not cancelled.is_set():
                post(prefix + "/finish", receipt)
                print("已回传", job["id"], flush=True)

        while True:
            try:
                if args.scheduler:
                    post("/tick")
                if args.node:
                    work()
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code in (401, 403):
                    raise SystemExit("账号授权已失效，请重新登录")
                print("平台响应异常", exc.response.status_code, flush=True)
                if args.once:
                    raise
            except httpx.TransportError:
                if args.once:
                    raise
                print("平台连接失败，稍后重试", flush=True)
            if args.once:
                return
            time.sleep(5 if args.node else 30)


if __name__ == "__main__":
    main()
