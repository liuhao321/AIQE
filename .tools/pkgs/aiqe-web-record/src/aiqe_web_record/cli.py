"""aiqe-web-record: minimal interactive web page recorder (screenshot + DOM)."""
from __future__ import annotations

import argparse
import sys

import json
import time

from aiqe_web_record import __version__, auth
from aiqe_web_record.paths import (
    clear_session_info,
    read_session_info,
)


def run_session(url: str, output: str) -> int:
    """Open headed Chromium with SNAP button; block until browser closes."""
    import asyncio
    from aiqe_web_record.session import RecorderSession  # lazy import

    existing = _running_session()
    if existing is not None:
        # 互斥：已经在录就别再弹一个窗口。
        # 重复启动是「AI 会话反复掉起浏览器弹窗」的主因之一。
        print(
            json.dumps(
                {
                    "ok": False,
                    "reason": "session already running",
                    "message": (
                        "已有录制会话在运行，拒绝再启动一个浏览器。"
                        "先 aiqe-web-record status 查看，"
                        "要结束旧会话用 aiqe-web-record stop。"
                    ),
                    "batchId": existing.get("batchId"),
                    "url": existing.get("url"),
                    "controlUrl": existing.get("controlUrl"),
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
        return 2

    session = RecorderSession(url=url, output_root=output)
    return asyncio.run(session.run())


def _pid_alive(pid: int) -> bool:
    """进程还在吗（用 psutil；没装就当不在）"""
    if pid <= 0:
        return False
    try:
        import psutil
    except ImportError:
        return False
    try:
        return psutil.pid_exists(pid)
    except Exception:  # noqa: BLE001
        return False


def _running_session() -> dict | None:
    """当前是否有一个还活着的录制会话；有就返回会话信息，没有就 None"""
    info = read_session_info()
    if not info:
        return None
    pid = int(info.get("pid") or 0)
    if pid and _pid_alive(pid):
        return info
    return None


def _post_control(control_url: str, path: str, payload: dict, timeout: float = 60.0) -> dict:
    """向录制会话的控制通道发一个 POST，返回解析后的 JSON"""
    import urllib.request

    # 本机回环地址，别走系统代理
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        control_url.rstrip("/") + path,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except Exception as exc:  # noqa: BLE001 - 把失败原因原样回给调用方
        return {"ok": False, "error": str(exc)}
    try:
        parsed = json.loads(raw)
    except ValueError:
        return {"ok": False, "error": f"invalid response: {raw[:200]}"}
    return parsed if isinstance(parsed, dict) else {"ok": False, "error": raw[:200]}


def _snapshot(module: str, func: str, desc: str) -> int:
    """外部触发一次采集（不依赖页面上的 SNAP 按钮能不能点）

    存在的意义：被测系统用原生 <dialog> / inert / 焦点陷阱时，
    页面上的面板点不动 —— 这条命令照样能把弹窗拍下来。
    """
    info = read_session_info()
    if not info:
        print(
            json.dumps(
                {"ok": False, "reason": "no session",
                 "message": "没有正在进行的录制会话，先 aiqe-web-record record <url>"},
                ensure_ascii=False,
            )
        )
        return 1
    pid = int(info.get("pid") or 0)
    if not (pid and _pid_alive(pid)):
        print(
            json.dumps(
                {"ok": False, "reason": "session not alive",
                 "message": "录制会话已不在（可能是残留的会话文件）"},
                ensure_ascii=False,
            )
        )
        return 1
    if not auth.is_authorized():
        print(
            json.dumps(
                {
                    "ok": False,
                    "reason": "not authorized",
                    "message": (
                        "未授权自动采集：请在浏览器的 SNAP 面板上"
                        "点「授权 AI 采集」后再试"
                    ),
                },
                ensure_ascii=False,
            )
        )
        return 3
    control_url = info.get("controlUrl")
    if not control_url:
        print(
            json.dumps(
                {"ok": False, "reason": "no control channel",
                 "message": "当前会话没有控制通道（老会话），需要重新启动 record"},
                ensure_ascii=False,
            )
        )
        return 1

    result = _post_control(
        control_url, "/shot", {"module": module, "func": func, "desc": desc}
    )
    result.setdefault("batchId", info.get("batchId"))
    result.setdefault("batchDir", info.get("batchDir"))
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("ok") else 1


def _session_status(wait: int = 0) -> int:
    """打印当前录制会话状态（有没有在跑、批次目录在哪）

    wait > 0 时轮询等待：浏览器启动要几秒，
    立刻查会拿到「还没写文件」的假阴性 → 调用方误判启动失败而反复重试。
    """
    deadline = time.time() + max(0, wait)
    while True:
        info = read_session_info()
        if info:
            pid = int(info.get("pid") or 0)
            if _pid_alive(pid):
                payload = {"running": True}
                payload.update(info)
                print(json.dumps(payload, ensure_ascii=False))
                return 0
            if time.time() >= deadline:
                clear_session_info()
                print(
                    json.dumps(
                        {"running": False, "reason": "stale session file"},
                        ensure_ascii=False,
                    ),
                )
                return 0
        else:
            if time.time() >= deadline:
                print(
                    json.dumps(
                        {"running": False, "reason": "no session"},
                        ensure_ascii=False,
                    ),
                )
                return 0
        time.sleep(0.5)


def _session_stop() -> int:
    """结束当前录制会话：先关浏览器，录制进程随之退出"""
    info = read_session_info()
    if not info:
        print(json.dumps({"stopped": False, "reason": "no session"}, ensure_ascii=False))
        return 0
    pid = int(info.get("pid") or 0)
    killed: list[int] = []

    try:
        import psutil
    except ImportError:
        psutil = None  # type: ignore

    if psutil is not None and pid:
        try:
            proc = psutil.Process(pid)
            for child in proc.children(recursive=True):
                if child.name().lower().startswith("chrome"):
                    try:
                        child.terminate()
                        killed.append(child.pid)
                    except Exception:  # noqa: BLE001
                        pass
        except Exception:  # noqa: BLE001 - 进程已经没了
            pass

    # 等录制进程自己收尾（它检测到没有 chrome 子进程就会退出）
    for _ in range(20):
        if not _pid_alive(pid):
            break
        time.sleep(0.5)

    if _pid_alive(pid):
        # 兜底：强制结束录制进程
        try:
            import psutil

            psutil.Process(pid).kill()
        except Exception:  # noqa: BLE001
            pass

    clear_session_info()
    print(
        json.dumps(
            {"stopped": True, "killed": killed, "batchId": info.get("batchId")},
            ensure_ascii=False,
        ),
    )
    return 0

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aiqe-web-record",
        description="Record a web page interactively: click the SNAP button to capture viewport + DOM.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command")

    record_cmd = subparsers.add_parser("record", help="open a URL in a headed browser with a SNAP button")
    record_cmd.add_argument("url", help="URL to record (e.g. https://example.com)")
    record_cmd.add_argument(
        "-o",
        "--output",
        default=".",
        help="batch root directory (default: current directory)",
    )

    status_cmd = subparsers.add_parser("status", help="查看当前是否有录制会话在运行")
    status_cmd.add_argument(
        "--wait",
        type=int,
        default=0,
        help="最多等待多少秒直到会话就绪（浏览器启动要几秒，立刻查会假阴性）",
    )
    subparsers.add_parser("stop", help="结束当前录制会话（关闭浏览器）")

    snap_cmd = subparsers.add_parser(
        "snapshot",
        help="外部触发一次采集（不依赖页面点击，适合弹窗/焦点陷阱场景）",
    )
    snap_cmd.add_argument("--module", default="", help="模块名，可用 '/' 分段（默认取页面标题）")
    snap_cmd.add_argument("--func", default="", help="功能点（默认「截图」）")
    snap_cmd.add_argument("--desc", default="", help="页面描述（可选）")

    auth_cmd = subparsers.add_parser(
        "auth",
        help="查看 / 授予 / 撤销「AI 自动采集」授权（一般用面板上的按钮）",
    )
    auth_cmd.add_argument("--grant", action="store_true", help="授予授权")
    auth_cmd.add_argument("--revoke", action="store_true", help="撤销授权")
    auth_cmd.add_argument(
        "--minutes", type=int, default=auth.DEFAULT_TTL_MINUTES, help="授权有效期（分钟）"
    )
    auth_cmd.add_argument(
        "--status", action="store_true", help="查看授权状态（不带任何参数时的默认动作）"
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "record":
        return run_session(args.url, args.output)

    if args.command == "status":
        return _session_status(getattr(args, "wait", 0))

    if args.command == "stop":
        return _session_stop()

    if args.command == "snapshot":
        return _snapshot(args.module, args.func, args.desc)

    if args.command == "auth":
        if args.grant and args.revoke:
            print(
                json.dumps(
                    {"ok": False, "reason": "--grant 与 --revoke 不能同时用"},
                    ensure_ascii=False,
                )
            )
            return 1
        if args.grant:
            auth.grant(args.minutes)
        elif args.revoke:
            auth.revoke()
        print(json.dumps(auth.status(), ensure_ascii=False))
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
