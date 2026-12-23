"""automation_report 模块共享路径工具

约定：
<project.workspace_path>/AI-自动化测试报告/
  └── plan-{YYYYMMDD-HHMMSS}-{slug}/        # 测试计划目录
        └── {YYYYMMDD-HHMMSS}/              # 单次执行（执行时间）
              ├── environment.properties    # 含 plan.id / plan.name
              ├── test_plan-*.py
              ├── allure-results/*.json     # 单次执行的用例结果
              └── allure-report/            # Allure 静态报告（index.html + assets）

- 计划 id 即目录名（plan-*）
- 执行 id 即子目录名（YYYYMMDD-HHMMSS）
- 列表/汇总全部从磁盘派生，不写 DB
"""
from __future__ import annotations

import re
from pathlib import Path

DIR_NAME = "AI-自动化测试报告"
PLAN_PREFIX = "plan-"

# 执行目录名：YYYYMMDD-HHMMSS（13 位数字-6 位数字）
_EXEC_DIR_RE = re.compile(r"^\d{8}-\d{6}$")


def reports_root(workspace_path: str) -> Path:
    """返回 AI-自动化测试报告 根目录（不存在返回 Path，不创建）"""
    return Path(workspace_path) / DIR_NAME


def list_plan_dirs(workspace_path: str) -> list[Path]:
    """列出 AI-自动化测试报告 下所有 plan-* 子目录（按 mtime 倒序）"""
    root = reports_root(workspace_path)
    if not root.is_dir():
        return []
    items = [
        p for p in root.iterdir()
        if p.is_dir() and p.name.startswith(PLAN_PREFIX)
    ]
    items.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return items


def plan_dir(workspace_path: str, plan_id: str) -> Path | None:
    """返回某个计划子目录的绝对路径（不存在返回 None）"""
    if not plan_id or any(ch in plan_id for ch in ("/", "\\", "..")):
        return None
    target = reports_root(workspace_path) / plan_id
    return target if target.is_dir() else None


def list_execution_dirs(plan_dir_path: Path) -> list[Path]:
    """列出某个计划下所有执行子目录（YYYYMMDD-HHMMSS），按目录名倒序"""
    if not plan_dir_path.is_dir():
        return []
    items = [
        p for p in plan_dir_path.iterdir()
        if p.is_dir() and _EXEC_DIR_RE.match(p.name)
    ]
    items.sort(key=lambda p: p.name, reverse=True)
    return items


def execution_dir(plan_dir_path: Path, exec_id: str) -> Path | None:
    """返回某次执行的目录（不存在返回 None）"""
    if not exec_id or any(ch in exec_id for ch in ("/", "\\", "..")):
        return None
    if not _EXEC_DIR_RE.match(exec_id):
        return None
    target = plan_dir_path / exec_id
    return target if target.is_dir() else None
