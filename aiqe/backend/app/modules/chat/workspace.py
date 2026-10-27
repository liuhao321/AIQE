"""项目工作空间绑定：给 Agent 挂上受限于项目目录的工具集

安全边界：
- 文件读写（Read / Write / Edit / Grep / Glob）只允许项目工作空间目录内的路径，
  越界直接报错 —— 这是后端强制的边界，不依赖模型自觉
- Bash（跑脚本）**默认关闭**，需要显式打开 `AI_ENABLE_BASH_TOOL`：
  Bash 不是操作系统级沙箱，它跑的是服务器上的真实进程、继承运行账号的全部权限，
  路径拦截只是启发式（命令可以变形绕过），挡不住有心的构造。
  所以默认不给，等明确要了再开。
"""
import os
import re
import shutil
import sys
from pathlib import Path

import agentscope
from agentscope.tool import Bash, Edit, Glob, Grep, Read, Toolkit, Write
from agentscope.tool._builtin._backend import LocalBackend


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


class ProjectBackend(LocalBackend):
    """把文件访问限制在项目工作空间目录内的本地 backend

    继承 AgentScope 的 `LocalBackend`（本地文件 / 进程 I/O），
    只在入口处加一层路径校验。
    """

    def __init__(self, root: str) -> None:
        self.root = str(Path(root).resolve())

    # ---------- 路径校验 ----------

    def resolve_path(self, path: str) -> str:
        """把路径解析成绝对路径，并确保它落在项目目录内"""
        if not path:
            raise WorkspaceAccessError("路径不能为空")
        p = Path(path)
        if not p.is_absolute():
            p = Path(self.root) / p
        p = Path(os.path.normpath(str(p)))
        try:
            p.relative_to(self.root)
        except ValueError:
            raise WorkspaceAccessError(
                f"路径超出项目工作空间范围，已拒绝：{path}",
            ) from None
        return str(p)

    def _guard_command(self, command: list[str]) -> None:
        """检查命令行里有没有越界路径"""
        for token in command:
            if _PARENT_RE.search(token):
                raise WorkspaceAccessError(
                    f"命令中不允许使用上级目录（..）：{token}",
                )
            if _GLOB_CHAR_RE.search(token):
                # 带通配符的是 glob 模式（不是路径），单独按模式校验
                self._guard_glob(token)
                continue
            for match in _ABS_PATH_RE.findall(token):
                if _is_trusted(match):
                    continue
                try:
                    self.resolve_path(match)
                except WorkspaceAccessError:
                    raise

    def _guard_glob(self, token: str) -> None:
        """校验 glob 模式：只管通配符之前的字面前缀

        `**/*`、`*.txt` 这类相对模式直接放行；
        `/etc/*` 这种绝对模式要拦。
        """
        raw = _ARG_PREFIX_RE.sub("", token)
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
        return await super().exec_shell(command, cwd=cwd or self.root, timeout=timeout)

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


def build_toolkit(workspace_path: str, enable_bash: bool = False) -> Toolkit:
    """构造绑定到项目工作空间的工具集

    Args:
        workspace_path: 项目工作空间目录
        enable_bash: 是否给 Agent Bash（跑脚本）。默认关闭 —— Bash 不是沙箱，
            开了就等于让模型在服务器上跑真实进程。
    """
    root = str(Path(workspace_path).resolve())
    backend = ProjectBackend(root)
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
    return Toolkit(tools=tools)


def available_tool_names(enable_bash: bool = False) -> list[str]:
    """当前环境实际能用的工具名（写进系统提示词，避免模型去调没有的工具）"""
    names = ["Read", "Write", "Edit", "Glob"]
    if shutil.which("rg"):
        names.append("Grep")
    if enable_bash:
        names.insert(0, "Bash")
    return names


def workspace_instructions(
    project_name: str,
    workspace_path: str,
    enable_bash: bool = False,
) -> str:
    """拼给 Agent 的工作空间说明（作为系统提示词的一段）"""
    names = available_tool_names(enable_bash)
    tools_desc = f"你可以使用 {' / '.join(names)} 读写文件"
    if enable_bash:
        tools_desc += "，并使用 Bash 在该目录下执行命令"
    if "Grep" not in names:
        tools_desc += "（本机没有安装 ripgrep，无法按内容搜索；请用 Glob 找文件再 Read 打开）"
    return (
        f"\n\n## 当前绑定的项目工作空间\n"
        f"- 项目：{project_name}\n"
        f"- 目录：{workspace_path}\n"
        f"- {tools_desc}。\n"
        f"- 所有路径都相对于该目录；访问目录之外的路径会被系统直接拒绝。"
    )
