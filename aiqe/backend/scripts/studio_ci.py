"""Start a project scenario and propagate its verdict to a CI job."""
import argparse
import os
import time
from urllib.parse import urlsplit

import httpx


def main():
    parser = argparse.ArgumentParser(description="触发 AIQE 回归并等待判定")
    parser.add_argument("--server", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--environment", required=True)
    parser.add_argument("--build", required=True)
    parser.add_argument("--request-key", required=True, help="同一项目中唯一的流水线尝试编号")
    parser.add_argument("--release", default="")
    parser.add_argument("--runner", default="local")
    parser.add_argument("--timeout", type=int, default=1800)
    args = parser.parse_args()
    server = urlsplit(args.server)
    if server.scheme != "https" and server.hostname not in ("localhost", "127.0.0.1", "::1"):
        parser.error("远程平台必须使用 HTTPS")
    token = os.getenv("AIQE_CI_TOKEN")
    if not token or not args.request_key.strip():
        parser.error("缺少 AIQE_CI_TOKEN 或触发编号")
    root = args.server.rstrip("/") + "/api/studio/" + args.project + "/runs"
    body = {k: getattr(args, k) for k in ("scenario", "environment", "runner", "release", "build")}
    body["requestKey"] = "ci-" + args.request_key

    def unpack(response):
        response.raise_for_status()
        data = response.json()
        if not data["ok"]:
            raise SystemExit(data["message"])
        return data["data"]

    with httpx.Client(headers={"Authorization": "Bearer " + token}, timeout=30, trust_env=False) as client:
        item = unpack(client.post(root, json=body))
        if any(item[k] != body[k] for k in ("scenario", "environment", "runner", "release", "build")):
            raise SystemExit("触发编号已被其他构建使用，请更换编号")
        print("AIQE", item["id"], flush=True)
        deadline = time.monotonic() + args.timeout
        while item["state"] in ("running", "queued"):
            if time.monotonic() > deadline:
                print("流水线等待超时，平台任务状态请在执行与复测中确认")
                return 2
            time.sleep(2)
            item = unpack(client.get(root + "/" + item["id"]))
        print(item["state"], item["passed"], "/", item["total"])
        return 0 if item["state"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
