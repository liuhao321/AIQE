"""项目工作空间绑定：给 Agent 挂上受限于项目目录的工具集

安全边界：
- 文件读写（Read / Write / Edit / Grep / Glob）只允许项目工作空间目录内的路径，
  越界直接报错 —— 这是后端强制的边界，不依赖模型自觉
- Bash（跑脚本）**默认关闭**，需要显式打开 `AI_ENABLE_BASH_TOOL`：
  Bash 不是操作系统级沙箱，它跑的是服务器上的真实进程、继承运行账号的全部权限，
  路径拦截只是启发式（命令可以变形绕过），挡不住有心的构造。
  所以默认不给，等明确要了再开。
"""
import locale
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import agentscope
from agentscope.tool import Bash, Edit, Glob, Grep, Read, Toolkit, Write
from agentscope.tool._builtin._backend import LocalBackend

from app.common import tool_cli


class WorkspaceAccessError(Exception):
    """路径超出项目工作空间范围"""


# 命令行 token 里可能藏着的绝对路径（POSIX 的 /xxx 和 Windows 的 C:\xxx）
# 只认「路径开头」的绝对路径：前面不能紧挨着单词字符，否则 `sub/x` 这种
# 相对路径里的斜杠会被误判成绝对路径
_ABS_PATH_RE = re.compile(r"(?<![\w.])(?:[A-Za-z]:[\\/]|/)[^\s'\"]*")
# 路径里的上一级目录
_PARENT_RE = re.compile(r"(?:^|[\\/])\.\.(?:[\\/]|$)")
# glob 通配符
_GLOB_CHAR_RE = re.compile(r"[*?\[]")
# `--pattern=xxx` 这种带参数前缀的 token
_ARG_PREFIX_RE = re.compile(r"^--?[\w-]+=")
# 网络 URL（scheme://...）—— 不是文件路径，不用做工作空间校验。
# `file://` 除外：那真的是文件路径，必须拦。
_URL_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*://[^\s'\"]*")
# Windows 命令行开关（/min /F /T ...）—— 只在 Windows 上当开关，
# POSIX 里 `/etc/passwd` 就是路径，必须拦
_WIN_SWITCH_RE = re.compile(r"^/[A-Za-z]{1,12}$")


def _oem_encoding() -> str:
    """cmd 读批处理文件用的 **OEM 代码页**（中文 Windows = cp936/GBK）

    用 ANSI 代码页会写错：用 OEM 才能让 cmd 正确解析文件里的中文路径。
    """
    try:
        import ctypes

        cp = int(ctypes.windll.kernel32.GetOEMCP())
        if cp > 0:
            return f"cp{cp}"
    except Exception:  # noqa: BLE001 - 非 Windows / 拿不到就退回默认
        pass
    return locale.getpreferredencoding(False)


def _strip_urls(token: str) -> str:
    """把 token 里的网络 URL 抹掉（`file://` 保留 —— 那是真路径）

    不抹的话 `aiqe-web-record record http://demo.example.com` 里的
    `//demo.example.com` 会被当成绝对路径 → 命令被拒。
    """
    def _repl(match: re.Match) -> str:
        scheme = match.group(0).split("://", 1)[0].lower()
        return match.group(0) if scheme == "file" else " "

    return _URL_RE.sub(_repl, token)


def _trusted_paths() -> tuple[set[str], list[str]]:
    """系统内部要用到的路径（不受项目目录限制）

    Glob 工具内部是靠 `python.exe + _glob_helper.py` 来做文件匹配的，
    这两个路径都在 Python 安装目录里，不在项目目录内 —— 它们是工具自己的
    实现细节，不是模型能用来逃逸的口子，所以放行。
    """
    files = {str(Path(sys.executable).resolve())}
    dirs = [
        str(Path(sys.executable).resolve().parent),
        str(Path(sys.prefix).resolve()),
        str(Path(agentscope.__file__).resolve().parent),
    ]
    return files, dirs


_TRUSTED_FILES, _TRUSTED_DIRS = _trusted_paths()


def _is_trusted(path: str) -> bool:
    """路径是否属于系统内部可信位置"""
    try:
        p = str(Path(path).resolve())
    except OSError:
        return False
    if p in _TRUSTED_FILES:
        return True
    return any(p.startswith(d) for d in _TRUSTED_DIRS)


# 第三方浏览器 CLI 一律拒绝：平台的浏览器**只有一条路**
# （MCP 工具 mcp__browser__* 或平台工具 StartCollectTask）。
#
# 为什么禁：AI 用 Bash 调外部浏览器工具时，会出现「调到的浏览器和采集用的不是一个」、
# 「登录态丢失」、「又弹一个浏览器窗口」这类错位 —— 而且没有授权闸门管着它。
_BANNED_BROWSER_CLI = (
    "playwright-cli",
    "agent-browser",
    "browser-use",
    "npx playwright",
    "playwright codegen",
    "@playwright/mcp",
)

class ProjectBackend(LocalBackend):
    """把文件访问限制在项目工作空间目录内的本地 backend

    继承 AgentScope 的 `LocalBackend`（本地文件 / 进程 I/O），
    只在入口处加一层路径校验。

    `extra_roots` 是**额外放行**的目录（如智能体的长期记忆目录
    `<智能体工作目录>/Memory`）。它们通常是项目工作空间的一部分，
    显式列出来是为了保证「智能体一定能读写自己的记忆目录」这条不变量
    —— 不依赖「记忆目录恰好在工作空间内」这个隐含前提。
    """

    def __init__(self, root: str, extra_roots: list[str] | None = None) -> None:
        self.root = str(Path(root).resolve())
        self.extra_roots = [
            str(Path(r).resolve()) for r in (extra_roots or []) if r
        ]

    # ---------- 路径校验 ----------

    def resolve_path(self, path: str) -> str:
        """把路径解析成绝对路径，并确保它落在允许的目录内"""
        if not path:
            raise WorkspaceAccessError("路径不能为空")
        p = Path(path)
        if not p.is_absolute():
            p = Path(self.root) / p
        p = Path(os.path.normpath(str(p)))
        for base in (self.root, *self.extra_roots):
            try:
                p.relative_to(base)
            except ValueError:
                continue
            return str(p)
        raise WorkspaceAccessError(
            f"路径超出项目工作空间范围，已拒绝：{path}",
        )


    def _guard_command(self, command: list[str]) -> None:
        """检查命令行里有没有越界路径"""
        # 第三方浏览器 CLI 一律拒绝：平台的浏览器只有一条路
        # （整条命令一起匹配，否则 "npx" + "playwright" 这种拆开的写法会漏掉）
        joined = " ".join(command).lower()
        for banned in _BANNED_BROWSER_CLI:
            if banned in joined:
                raise WorkspaceAccessError(
                    f"命令里包含第三方浏览器工具（{banned}），已拒绝："
                    "平台的浏览器只有一条路 —— 浏览/交互用 MCP 工具 mcp__browser__*，"
                    "批量采集用平台工具 StartCollectTask。"
                )
        for raw in command:
            # URL 里的内容不是文件路径（`file://` 除外），先抹掉再校验
            token = _strip_urls(raw)
            if _PARENT_RE.search(token):
                raise WorkspaceAccessError(
                    f"命令中不允许使用上级目录（..）：{raw}",
                )
            if _GLOB_CHAR_RE.search(token):
                # 带通配符的是 glob 模式（不是路径），单独按模式校验
                self._guard_glob(token)
                continue
            for match in _ABS_PATH_RE.findall(token):
                if _is_trusted(match):
                    continue
                if self._is_win_switch(match):
                    continue
                try:
                    self.resolve_path(match)
                except WorkspaceAccessError:
                    raise

    def _is_win_switch(self, token: str) -> bool:
        """Windows 的命令行开关（`/min` / `/F` / `/T`）不是路径

        只在 Windows 上放行 —— POSIX 里 `/etc/passwd` 就是路径，必须拦。
        """
        if self.os_name != "nt":
            return False
        return bool(_WIN_SWITCH_RE.match(token))

    def _guard_glob(self, token: str) -> None:
        """校验 glob 模式：只管通配符之前的字面前缀

        `**/*`、`*.txt` 这类相对模式直接放行；
        `/etc/*` 这种绝对模式要拦。
        """
        raw = _ARG_PREFIX_RE.sub("", _strip_urls(token))
        idx = min(
            (i for i in (raw.find(c) for c in "*?[") if i != -1),
            default=len(raw),
        )
        prefix = raw[:idx]
        if not prefix:
            return
        for match in _ABS_PATH_RE.findall(prefix):
            if _is_trusted(match):
                continue
            self.resolve_path(match)

    # ---------- 受限的 I/O ----------

    async def exec_shell(self, command, *, cwd=None, timeout=None):
        self._guard_command(command)
        script_path = self._write_shell_script(command)
        try:
            return await super().exec_shell(
                ["cmd", "/c", script_path] if script_path else command,
                cwd=cwd or self.root,
                timeout=timeout,
            )
        finally:
            if script_path:
                try:
                    os.unlink(script_path)
                except OSError:
                    pass

    def _write_shell_script(self, command: list[str]) -> str | None:
        """Windows：把命令原样写进临时 .cmd 文件再执行

        **为什么必须绕这一下**：AgentScope 的 Bash 工具用 `cmd /c <整条命令>`
        跑命令。Python 的 `list2cmdline` 会把命令里的 `"` 转义成 `\\"`，
        而 cmd **只认 `^` 转义、不认反斜杠** —— 于是：

        - `echo "hello world"` 实际输出 `\\"hello world\\"`，带引号的参数全废
        - `start "" /min xxx` 的空标题被拆成两个 `\\`，
          start 去找一个叫 `\\` 的程序 → 弹「Windows 找不到 '\\\\' 文件」的窗，
          而且**卡住**（Bash 调用一直等这个窗被关掉）

        把命令原样写进 .cmd 文件、再 `cmd /c <文件>`，cmd 自己解析文件内容，
        引号语义完全正确 —— 在 Windows 上写 .cmd 本来就是标准做法。

        **编码**：cmd 读 .cmd 用的是 **OEM 代码页**（中文 Windows 是 936/GBK），
        所以临时文件按 OEM 码页写，**并且不写 chcp** ——
        在批处理文件中途切代码页会让 cmd 的多字节解析错位，
        把命令行拦腰截断（实测 aiqe-web-record 被截成 eb-record）。
        输出字节不受影响：工具写出的 UTF-8 字节由后端按 UTF-8 解码，AI 读到的仍是正常中文。

        Returns:
            临时 .cmd 的路径；不适用（非 Windows / 不是 cmd 包装）时返回 None
        """
        if self.os_name != "nt":
            return None
        if len(command) != 3:
            return None
        if command[0].lower() != "cmd" or command[1].lower() not in ("/c", "/k"):
            return None
        script = command[2]
        try:
            fd, path = tempfile.mkstemp(prefix="aiqe_cmd_", suffix=".cmd")
        except OSError:
            return None
        text = script.replace("\r\n", "\n").replace("\r", "\n")
        body = "@echo off\r\n" + text.replace("\n", "\r\n") + "\r\n"

        encoding = _oem_encoding()
        try:
            data = body.encode(encoding)
        except UnicodeEncodeError:
            # 极少数字符 OEM 码页装不下 → 退回 UTF-8 + chcp 65001
            data = (
                "@echo off\r\nchcp 65001 > nul\r\n"
                + text.replace("\n", "\r\n") + "\r\n"
            ).encode("utf-8")

        try:
            with os.fdopen(fd, "wb") as fp:
                fp.write(data)
        except OSError:
            try:
                os.unlink(path)
            except OSError:
                pass
            return None
        return path

    async def read_file(self, path: str) -> bytes:
        return await super().read_file(self.resolve_path(path))

    async def write_file(self, path: str, data: bytes) -> None:
        await super().write_file(self.resolve_path(path), data)

    async def read_stream(self, path: str, chunk_size: int = 1048576):
        async for chunk in super().read_stream(self.resolve_path(path), chunk_size):
            yield chunk

    async def write_stream(self, path: str, stream) -> None:
        await super().write_stream(self.resolve_path(path), stream)

    async def getcwd(self) -> str:
        return self.root

    async def file_exists(self, path: str) -> bool:
        return await super().file_exists(self.resolve_path(path))

    async def is_dir(self, path: str) -> bool:
        return await super().is_dir(self.resolve_path(path))

    async def list_dir(self, path: str, *, recursive: bool = False) -> list[str]:
        return await super().list_dir(self.resolve_path(path), recursive=recursive)

    async def scandir(self, path: str):
        return await super().scandir(self.resolve_path(path))

    async def stat(self, path: str):
        return await super().stat(self.resolve_path(path))

    async def stat_mtime(self, path: str) -> float | None:
        return await super().stat_mtime(self.resolve_path(path))

    async def delete_path(self, path: str) -> None:
        await super().delete_path(self.resolve_path(path))


def build_toolkit(
    workspace_path: str,
    enable_bash: bool = False,
    skills_or_loaders: list | None = None,
    mcps: list | None = None,
    extra_tools: list | None = None,
    extra_roots: list[str] | None = None,
) -> Toolkit:
    """构造绑定到项目工作空间的工具集

    Args:
        workspace_path: 项目工作空间目录
        enable_bash: 是否给 Agent Bash（跑脚本）。默认关闭 —— Bash 不是沙箱，
            开了就等于让模型在服务器上跑真实进程。
        skills_or_loaders: 额外的 Skill 来源（智能体绑定的那些）。
            Skill 不是工具，Agent 要先调「Skill 查看器」读它的完整说明。
        mcps: 额外的 MCP 客户端（智能体绑定的那些）。
            **有状态的（STDIO）必须已经 connect 好了** —— Toolkit 会检查。
        extra_tools: 额外的工具（如录制工具）。挂进来的工具自己管权限边界。
        extra_roots: backend 额外放行的目录（如智能体的长期记忆目录）。
            Read / Write / Edit 三个文件工具用同一个 backend，
            所以这个目录**显式**在可读可写范围内 —— 智能体靠它们
            在自己的 Memory 目录里建和改 .md 文件。
    """
    root = str(Path(workspace_path).resolve())
    backend = ProjectBackend(root, extra_roots)
    tools = [
        Read(backend=backend),
        Write(backend=backend),
        Edit(backend=backend),
        Glob(backend=backend),
    ]
    # Grep 依赖 ripgrep（rg）这个外部命令，没装就不能给，
    # 否则模型一调它就会报错
    if shutil.which("rg"):
        tools.append(Grep(backend=backend))
    if enable_bash:
        tools.insert(0, Bash(cwd=root, backend=backend))
    tools.extend(extra_tools or [])
    return Toolkit(
        tools=tools,
        skills_or_loaders=list(skills_or_loaders or []),
        mcps=list(mcps or []),
    )


def available_tool_names(
    enable_bash: bool = False,
    extra_tools: list | None = None,
) -> list[str]:
    """当前环境实际能用的工具名（写进系统提示词，避免模型去调没有的工具）"""
    names = ["Read", "Write", "Edit", "Glob"]
    if shutil.which("rg"):
        names.append("Grep")
    if enable_bash:
        names.insert(0, "Bash")
    names.extend(getattr(t, "name", "") for t in (extra_tools or []))
    return [n for n in names if n]


def workspace_instructions(
    project_name: str,
    workspace_path: str,
    enable_bash: bool = False,
    extra_tools: list | None = None,
) -> str:
    """拼给 Agent 的工作空间说明（作为系统提示词的一段）

    文件工具的根目录**恒为项目工作空间**（选了智能体也不换），所以标题是固定的。
    """
    names = available_tool_names(enable_bash, extra_tools)
    tools_desc = f"你可以使用 {' / '.join(names)} 读写文件"
    if enable_bash:
        tools_desc += "，并使用 Bash 在该目录下执行命令"
    if "Grep" not in names:
        tools_desc += "（本机没有安装 ripgrep，无法按内容搜索；请用 Glob 找文件再 Read 打开）"
    extra_hint = ""
    if any(
        getattr(t, "name", "") == "StartHttpRecording"
        for t in (extra_tools or [])
    ):
        mitmproxy_record = tool_cli.mitmproxy_record_cmd()
        extra_hint = (
            "\n- 抓包录制用 StartHttpRecording / StopHttpRecording / "
            "HttpRecordingStatus / InspectHttpRecording 这几个工具。"
            f"录制是常驻后台进程，**不要**用 Bash 去跑 {mitmproxy_record}。"
            "录制出来的 raw*.json 可能很大，看内容请用 InspectHttpRecording 拿摘要，"
            "不要直接 Read。"
        )
    bash_hint = ""
    if enable_bash:
        web_record = tool_cli.web_record_cmd()
        bash_hint = (
            f"\n- 录制类 CLI（`{web_record} record` 等）是**常驻前台进程**："
            "Bash 工具最长 600 秒，超时会把它杀掉。"
            "在 Windows 上用 `start \"\" /min <命令>` 后台启动 —— "
            "命令立刻返回，进程在新的最小化控制台里继续跑。"
            f"\n- 录制会话**全局只能有一个**：启动前先 "
            f"`{web_record} status --wait 20` 确认；已有会话时 `record` 会直接拒绝"
            "（不要反复重启浏览器，那会不停弹窗口）。"
            f"\n- 调用本机安装的工具时**只用命令名**（如 `{web_record}`），"
            "不要写完整安装路径 —— 完整路径在工作空间之外，会被安全检查拒绝。"
            "\n- 命令行里**可以直接带中文路径**（平台按系统 OEM 码页处理临时脚本），"
            "不要因为路径带中文就绕道改用文件工具。"
        )
    return (
        f"\n\n## 当前绑定的项目工作空间\n"
        f"- 项目：{project_name}\n"
        f"- 目录：{workspace_path}\n"
        f"- {tools_desc}。\n"
        f"- 所有路径都相对于该目录；访问目录之外的路径会被系统直接拒绝。"
        f"- 本次会话的产出数据都写在这个目录里。"
        f"{extra_hint}"
        f"{bash_hint}"
    )
