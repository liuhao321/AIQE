"""本地 skill 目录加载（Phase 2 修正版：走 agentscope 原生机制）。

agentscope 2.0 已经原生支持 skill：LocalSkillLoader + Toolkit(skills_or_loaders=...)。
Agent 想用某个 skill 时，会先调内置的 SkillViewer 工具读全文，再按 skill 的指示干活。

我们这一层做的事很薄：
  - 校验 --skills-dir 路径存在
  - 每个目录转成一个 LocalSkillLoader
  - 返回给 agent.py，让它传给 Toolkit

参考 demo：D:\\Code\\AIQECourse\\Phase2\\aiqe-test-runner\\03-agentScope\\02-demo-skills.py
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable

from .errors import SkillsDirNotFound


def build_skill_loaders(skills_dirs: Iterable[str]) -> list:
    """把 --skills-dir 列表转成 LocalSkillLoader 列表。

    每个目录必须存在且是目录，否则抛 SkillsDirNotFound（不要静默跳过，
    用户挂 skill 进来是希望 AI 看到这块知识，沉默是最差的失败方式）。

    返回值是 LocalSkillLoader 实例列表，直接传给 Toolkit(skills_or_loaders=...)。
    """
    try:
        from agentscope.skill import LocalSkillLoader
    except Exception as e:
        # 跟其它 agentscope import 一样，包成 AgentImportError 让上层统一处理
        from .errors import AgentImportError
        raise AgentImportError(str(e)) from e

    loaders: list = []
    for raw in skills_dirs:
        if not raw:
            continue
        p = Path(raw).expanduser().resolve()
        if not p.is_dir():
            raise SkillsDirNotFound(str(p))
        # scan_subdir=True 让 .aiqe/skills/<sub-skill>/ 这样的子目录也被发现
        # （与 02-demo-skills.py 的写法对齐）
        loaders.append(LocalSkillLoader(directory=str(p), scan_subdir=True))

    return loaders
