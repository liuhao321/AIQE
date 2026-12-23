"""外部测试工具链的命令名解析

平台里所有「调本机安装的测试工具」的地方都走这里：
界面录制 / 抓包录制 / 接口 CLI / 自动化执行器。

命令名来自配置（settings.TOOL_*_CMD），每个配置是**逗号分隔的候选名**，
按顺序在 PATH 上探测：

- 装了哪个名字就用哪个
- 一个都没装 → 用候选里的第一个，提示词里写的也是它

改名流程：把工具重新打包安装成新名字 → 装完自动生效，
不需要改代码；也可以在 .env 里覆盖 TOOL_*_CMD。
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from app.config import settings


def _candidates(raw: str) -> list[str]:
    """把逗号分隔的配置拆成候选名列表"""
    return [c.strip() for c in (raw or "").split(",") if c.strip()]


def _pick(raw: str) -> str:
    """取第一个在 PATH 上的候选名；都没有就用第一个（品牌名）"""
    names = _candidates(raw) or [""]
    for name in names:
        if shutil.which(name):
            return name
    return names[0]


def web_record_cmd() -> str:
    """界面录制 CLI（启动浏览器 + 悬浮球采集 DOM/截图）"""
    return _pick(settings.TOOL_WEB_RECORD_CMD)


def mitmproxy_record_cmd() -> str:
    """抓包录制 CLI（起 mitmweb + 控制面板）"""
    return _pick(settings.TOOL_MITMPROXY_RECORD_CMD)


def api_cli_cmd() -> str:
    """接口执行 CLI"""
    return _pick(settings.TOOL_API_CLI_CMD)


def web_cli_cmd() -> str:
    """Web 自动化执行 CLI"""
    return _pick(settings.TOOL_WEB_CLI_CMD)


def android_cli_cmd() -> str:
    return _pick(settings.TOOL_ANDROID_CLI_CMD)


def test_runner_cmd() -> str:
    """自动化执行器（跑测试计划）"""
    return _pick(settings.TOOL_TEST_RUNNER_CMD)


def mitmproxy_record_modules() -> list[str]:
    """抓包录制 CLI 的 python 模块名候选（找不到可执行文件时回退 python -m 调用）"""
    return _candidates(settings.TOOL_MITMPROXY_RECORD_MODULE)


def mitmproxy_record_skill() -> str:
    """抓包录制技能在项目工作空间里的目录名（.aiqe/skills/<name>）"""
    return settings.TOOL_MITMPROXY_RECORD_SKILL


# ============================================================
# 运行环境
# ============================================================
def tool_path_dirs() -> list[Path]:
    """可能装有外部工具的目录（按优先级）

    1. 当前解释器所在目录 —— 也就是**项目虚拟环境**的 Scripts 目录
       （Windows 下直接跑 .venv\Scripts\python.exe 不会自动把它加进 PATH，
        智能体用 Bash 调 "aiqe-web-record" 就会「命令找不到」）
    2. 配置 TOOL_SEARCH_DIRS 里指定的目录（相对仓库根）
    """
    dirs: list[Path] = []
    exe_dir = Path(sys.executable).parent
    if exe_dir.is_dir():
        dirs.append(exe_dir)

    repo_root = Path(__file__).resolve().parents[4]
    for rel in _candidates(settings.TOOL_SEARCH_DIRS):
        target = Path(rel)
        if not target.is_absolute():
            target = repo_root / rel
        if target.is_dir():
            dirs.append(target)
    return dirs


def prepare_tool_path() -> list[str]:
    """把上面这些目录加进当前进程的 PATH

    调用时机：服务启动时（app/main.py）。
    这样既能让 shutil.which 找到工具，也能让智能体的 Bash 子进程继承到 PATH。

    Returns:
        实际加进去的目录
    """
    added: list[str] = []
    current = os.environ.get("PATH", "")
    parts = [p for p in current.split(os.pathsep) if p]
    for d in tool_path_dirs():
        s = str(d)
        if s not in parts:
            parts.insert(0, s)
            added.append(s)
    if added:
        os.environ["PATH"] = os.pathsep.join(parts)
    return added
