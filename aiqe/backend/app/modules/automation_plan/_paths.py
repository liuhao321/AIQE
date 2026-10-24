"""automation_plan 模块共享路径工具

约定：
<project.workspace_path>/AI-自动化测试计划/
  └── plan-{YYYYMMDD}-{HHMMSS}-{slug}/      # 每个计划一个子目录
        └── meta.yaml                       # {id, name, description, flows, environment, strategy, notification}

- id 在 meta.yaml 内部，为 UUID v4；前端用此 id 引用计划
- 目录名仅作"可读性 + 唯一性"用，编辑名称时 **不重命名目录**
- id → 目录的映射：扫描 plan-* 子目录，逐一读 meta.yaml 中的 id 字段
"""
from __future__ import annotations

import re
import time
from pathlib import Path

DIR_NAME = "AI-自动化测试计划"
META_FILE = "meta.yaml"
PLAN_PREFIX = "plan-"

# Windows 保留字符 + 控制字符；用 _ 替代
_DIRNAME_FORBIDDEN_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def plans_root(workspace_path: str) -> Path:
    """返回 AI-自动化测试计划 根目录（不存在则创建）"""
    p = Path(workspace_path) / DIR_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


def _timestamp_str() -> str:
    """生成 YYYYMMDD-HHMMSS 时间戳"""
    return time.strftime("%Y%m%d-%H%M%S", time.localtime())


def _slugify(name: str, max_len: int = 60) -> str:
    """把计划名转成目录名可读部分

    - 把保留字符替换为 _
    - 合并连续 _
    - 去掉首尾 _
    - 限制最大长度（按字符截断）
    - 如果结果为空返回 None
    """
    if not name:
        return ""
    s = name.strip()
    s = _DIRNAME_FORBIDDEN_RE.sub("_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    if len(s) > max_len:
        s = s[:max_len].rstrip("_")
    return s


def build_plan_dir_name(name: str) -> str:
    """基于计划名 + 当前时间生成目录名（plan-YYYYMMDD-HHMMSS-slug）

    - 如果 slug 为空，目录名只有时间戳部分
    - 时间戳重复也不致命——后续会再补充短哈希
    """
    ts = _timestamp_str()
    slug = _slugify(name)
    if slug:
        return f"{PLAN_PREFIX}{ts}-{slug}"
    return f"{PLAN_PREFIX}{ts}"


def plan_dir(workspace_path: str, dir_name: str) -> Path:
    """返回某个计划子目录的绝对路径（不创建）"""
    return plans_root(workspace_path) / dir_name


def meta_file(workspace_path: str, dir_name: str) -> Path:
    """返回某个计划 meta.yaml 路径（不创建）"""
    return plan_dir(workspace_path, dir_name) / META_FILE


def list_plan_dirs(workspace_path: str) -> list[Path]:
    """列出 AI-自动化测试计划 下所有 plan-* 子目录（按 mtime 倒序）"""
    root = plans_root(workspace_path)
    items = [
        p for p in root.iterdir()
        if p.is_dir() and p.name.startswith(PLAN_PREFIX)
    ]
    items.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return items


def find_dir_by_id(workspace_path: str, plan_id: str) -> Path | None:
    """id 即目录名（与 Phase1 参考一致）；直接拼路径并验证 meta.yaml 存在

    - 找不到或没有 meta.yaml → 返回 None
    - 调用方负责对 plan_id 做路径穿越校验（service._validate_id 已做）
    """
    if not plan_id:
        return None
    target = plans_root(workspace_path) / plan_id
    if not target.is_dir():
        return None
    if not (target / META_FILE).is_file():
        return None
    return target


def unique_plan_dir_name(workspace_path: str, base_name: str) -> str:
    """生成不冲突的目录名：base_name 已存在就追加 -2 / -3 / ...

    - 仅基于目录名判断（不读 meta.yaml），并发创建极小概率撞，撞了就再加
    """
    root = plans_root(workspace_path)
    if not (root / base_name).exists():
        return base_name
    # 拆分前缀与主体（去掉末尾 -N）
    m = re.match(r"^(.*?)(-(\d+))$", base_name)
    if m:
        head, n = m.group(1), int(m.group(3))
        i = n
        while (root / f"{head}-{i}").exists():
            i += 1
        return f"{head}-{i}"
    i = 2
    while (root / f"{base_name}-{i}").exists():
        i += 1
    return f"{base_name}-{i}"