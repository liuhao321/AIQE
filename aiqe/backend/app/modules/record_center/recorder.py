"""录制子进程封装：拉起 / 停止 / 探端口（抓包录制 CLI）

CLI 的命令名由 `app.common.tool_cli` 解析（配置里配候选名，
装了新名用新名、只装了旧名自动回退），这里不写死任何品牌名。

只依赖 stdlib（不碰 DB、不碰 FastAPI），所以测试里可以单独打桩。

为什么不用 AgentScope 的 Bash 工具跑：`record` 是**常驻前台进程**
（起 mitmweb → 等 Web UI → 起控制面板 → 等用户点「🛑 停止录制」），
Bash 工具最长 600 秒会超时杀进程，录制必然中断。
"""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.common import tool_cli

# CLI 的可执行文件名（按配置解析，见 app.common.tool_cli）
def cli_name() -> str:
    """当前实际使用的抓包录制 CLI 命令名"""
    return tool_cli.mitmproxy_record_cmd()


# 控制面板的停止端点（CLI 的 recorder/control_panel.py 里定义）
CONTROL_STOP_PATH = "/__recorder_stop__"
# 录制日志文件名（落在批次目录里）
LOG_NAME = "recorder.log"


def find_cli() -> list[str]:
    """定位 CLI 的启动命令

    优先用安装好的可执行文件；找不到就退回 `python -m`（模块名同样按候选探测）。
    """
    exe = shutil.which(cli_name())
    if exe:
        return [exe]
    # 注意：录制 CLI 的 `__main__.py` 调 main() 时没有 sys.exit()，
    # 所以 `python -m` 的退出码恒为 0 —— 不能拿退出码判断成败。
    for module in tool_cli.mitmproxy_record_modules():
        if _module_installed(module):
            return [sys.executable, "-m", module]
    modules = tool_cli.mitmproxy_record_modules()
    return [sys.executable, "-m", modules[0] if modules else cli_name()]


def _module_installed(module: str) -> bool:
    """python 模块能不能 import（用 importlib 找，不真的执行）"""
    import importlib.util

    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def cli_available() -> bool:
    """CLI 能不能用（可执行文件在 PATH 里，或者装了同名包）"""
    if shutil.which(cli_name()):
        return True
    return any(_module_installed(m) for m in tool_cli.mitmproxy_record_modules())


def mitmweb_available() -> bool:
    """mitmweb 在不在 PATH 里

    CLI 自己找不到 mitmweb 会去 `pip install mitmproxy` —— 那是个几分钟的网络操作，
    不该在后台偷偷发生，所以启动前先探一下，缺了直接报错。
    """
    return shutil.which("mitmweb") is not None


def make_batch_id(output_root: Path, now: datetime | None = None) -> str:
    """算批次号：`%Y%m%d-%H%M%S`，同秒重复就加 `-2` / `-3` 后缀"""
    base = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    candidate, n = base, 1
    while (output_root / candidate).exists():
        n += 1
        candidate = f"{base}-{n}"
    return candidate


def _creation_flags() -> int:
    """Windows：脱离父进程组 + 不弹控制台窗口

    服务端通常没有可见控制台，弹窗会挡住用户的屏幕；
    独立进程组保证服务端退出 / Ctrl+C 不影响录制。
    """
    if os.name != "nt":
        return 0
    return subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW


@dataclass
class Recording:
    """一次录制的进程信息"""

    proc: subprocess.Popen
    """CLI 子进程"""

    batch_id: str
    """批次号"""

    batch_dir: Path
    """批次目录（录制文件落在这里）"""

    output_root: Path
    """输出根目录"""

    proxy_port: int
    """mitmproxy 代理端口（客户端指向这里）"""

    web_port: int
    """mitmweb Web UI 端口"""

    control_port: int
    """控制面板端口（含「🛑 停止录制」按钮）"""

    started_at: float
    """启动时刻（时间戳）"""

    @property
    def control_url(self) -> str:
        """控制面板地址"""
        return f"http://127.0.0.1:{self.control_port}/"

    @property
    def proxy_address(self) -> str:
        """代理地址"""
        return f"127.0.0.1:{self.proxy_port}"

    def running(self) -> bool:
        """子进程还活着吗"""
        return self.proc.poll() is None


def spawn_record(
    *,
    output_root: Path,
    batch_id: str,
    proxy_port: int,
    web_port: int,
    control_port: int,
    resource_filter: str = "off",
    open_browser: bool = True,
) -> Recording:
    """拉起录制子进程

    - 脱离父进程（Windows 用 creationflags，POSIX 用 start_new_session）
    - stdout/stderr 落到 `<批次目录>/recorder.log`（写文件不写管道：不会缓冲死锁）
    - stdin 给 DEVNULL（子进程不去抢服务端的控制台输入）
    """
    batch_dir = output_root / batch_id
    batch_dir.mkdir(parents=True, exist_ok=True)

    cmd = find_cli() + [
        "record",
        # 必须传绝对路径：CLI 会按子进程的 CWD 解析 --output
        "--output", str(output_root),
        "--batch-id", batch_id,
        "--port", str(proxy_port),
        "--web-port", str(web_port),
        "--control-port", str(control_port),
        "--resource-filter", resource_filter,
    ]
    if not open_browser:
        cmd.append("--no-browser")

    log_fp = (batch_dir / LOG_NAME).open("w", encoding="utf-8")
    try:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=log_fp,
            stderr=subprocess.STDOUT,
            close_fds=True,
            creationflags=_creation_flags(),
            start_new_session=(os.name != "nt"),
        )
    finally:
        # 子进程已经拿到了自己的句柄，父进程这份可以关了
        log_fp.close()

    return Recording(
        proc=proc,
        batch_id=batch_id,
        batch_dir=batch_dir,
        output_root=output_root,
        proxy_port=proxy_port,
        web_port=web_port,
        control_port=control_port,
        started_at=time.time(),
    )


def port_open(host: str, port: int, timeout: float = 0.5) -> bool:
    """端口能不能连上"""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def wait_ready(recording: Recording, timeout: float) -> tuple[bool, str]:
    """等控制面板端口就绪

    Returns:
        (是否就绪, 失败原因)
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        code = recording.proc.poll()
        if code is not None:
            return False, f"录制进程提前退出（退出码 {code}）"
        if port_open("127.0.0.1", recording.control_port):
            return True, ""
        time.sleep(0.3)
    return False, f"等待控制面板就绪超时（{timeout:.0f} 秒）"


def request_stop(recording: Recording, timeout: float = 5.0) -> bool:
    """请求控制面板优雅停止（POST /__recorder_stop__）

    这是**首选**的停止方式：CLI 收到信号后会 SIGTERM mitmweb，
    mitmweb 的 `done()` 钩子会把缓存的 flow 刷进 raw 文件。

    Returns:
        请求有没有发成功
    """
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{recording.control_port}{CONTROL_STOP_PATH}",
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout):
            return True
    except (urllib.error.URLError, OSError, ValueError):
        return False


def force_stop(recording: Recording) -> None:
    """降级停止：调 CLI 自带的 `stop`（强杀 mitmweb，会跳过刷盘钩子）"""
    try:
        subprocess.run(
            find_cli() + ["stop"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        pass


def terminate(recording: Recording) -> None:
    """最后兜底：把 CLI 子进程本身结束掉"""
    try:
        if recording.proc.poll() is None:
            recording.proc.terminate()
            try:
                recording.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                recording.proc.kill()
    except (OSError, ValueError):
        pass


def stop_record(recording: Recording, timeout: float) -> str:
    """停止一次录制

    顺序：控制面板优雅停止 → 等 CLI 自己退出 → CLI `stop` 强杀 → terminate 兜底。

    Returns:
        停止方式的说明
    """
    graceful = request_stop(recording)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if recording.proc.poll() is not None:
            return "已优雅停止（raw 文件已刷盘）" if graceful else "已停止"
        time.sleep(0.3)

    # 降级：CLI 的 stop 是 taskkill /F，会跳过 mitmweb 的 done() 钩子（raw 可能丢）
    force_stop(recording)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if recording.proc.poll() is not None:
            return "已强制停止（raw 文件可能不完整，建议重新录制）"
        time.sleep(0.3)

    terminate(recording)
    return "已强制结束录制进程"


def read_log_tail(batch_dir: Path, lines: int = 20) -> str:
    """读录制日志的尾部（启动失败时用来告诉用户原因）"""
    log_path = batch_dir / LOG_NAME
    if not log_path.is_file():
        return ""
    try:
        content = log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(content.splitlines()[-lines:])


def list_raw_files(batch_dir: Path) -> list[str]:
    """批次目录里的 raw 文件（按编号排序）"""
    if not batch_dir.is_dir():
        return []
    return sorted(p.name for p in batch_dir.glob("raw*.json"))
