"""skill_center 模块的共享路径工具

约定：
<project.workspace_path>/.aiqe/skills/
  └── <skill-name>/            # 每个 Skill 一个独立目录（目录名 = Skill 名称）
        └── SKILL.md            # 技能说明文件（YAML frontmatter + Markdown 正文）

- `.aiqe` 是 AIQE 平台在项目工作空间下的约定目录（与 `--skills-dir .aiqe\\skills` 对齐）
- Skill 名称即目录名，因此必须做路径合法性校验（禁止 . / .. / 路径分隔符 / Windows 保留字符）
"""
from __future__ import annotations

import re
from pathlib import Path

# AIQE 约定目录
AIQE_DIR_NAME = ".aiqe"
SKILLS_DIR_NAME = "skills"

# 每个 Skill 目录下的说明文件名
SKILL_FILE_NAME = "SKILL.md"

# 随平台发布的技能属于运行时资源，安装到项目工作空间供 Agent 使用，
# 但不应混入项目自己的 Skill 资产列表。项目 Skill 中心只维护用户新增或上传的技能。
BUILTIN_SKILLS_ROOT = Path(__file__).resolve().parents[1] / "studio" / "skills"

# Skill 名称（= 目录名）最大长度
NAME_MAX_LEN = 100

# Windows 保留字符 + 控制字符（禁止出现在目录名里）
_NAME_FORBIDDEN_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def skills_root(workspace_path: str) -> Path:
    """返回 <workspace>/.aiqe/skills（不存在则创建）"""
    p = Path(workspace_path) / AIQE_DIR_NAME / SKILLS_DIR_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


def skills_root_path(workspace_path: str) -> Path:
    """返回 <workspace>/.aiqe/skills（**不创建**，仅用于展示路径）"""
    return Path(workspace_path) / AIQE_DIR_NAME / SKILLS_DIR_NAME


def skill_dir(workspace_path: str, name: str) -> Path:
    """返回某个 Skill 的目录路径（不创建）"""
    return skills_root_path(workspace_path) / name


def skill_file(workspace_path: str, name: str) -> Path:
    """返回某个 Skill 的 SKILL.md 路径（不创建）"""
    return skill_dir(workspace_path, name) / SKILL_FILE_NAME


def list_skill_dirs(workspace_path: str) -> list[Path]:
    """列出 .aiqe/skills 下所有 Skill 目录（跳过隐藏目录，按名称排序）"""
    root = skills_root(workspace_path)
    try:
        items = [p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")]
    except OSError:
        return []
    items.sort(key=lambda p: p.name.lower())
    return items


def is_builtin_copy(workspace_path: str, name: str) -> bool:
    """判断项目中的技能是否仍是平台模板原样安装的副本。

    用户可以编辑与内置技能同名的项目技能，编辑后它应重新出现在项目列表中。
    """
    source = BUILTIN_SKILLS_ROOT / name / SKILL_FILE_NAME
    target = skill_file(workspace_path, name)
    if not source.is_file() or not target.is_file():
        return False
    try:
        return source.read_bytes() == target.read_bytes()
    except OSError:
        return False


def is_valid_name(name: str) -> bool:
    """Skill 名称（目录名）是否合法"""
    if not name or not name.strip():
        return False
    if len(name) > NAME_MAX_LEN:
        return False
    if name in (".", ".."):
        return False
    if name.strip() != name:          # 不允许首尾空白
        return False
    if _NAME_FORBIDDEN_RE.search(name):
        return False
    return True


def sanitize_name(raw: str) -> str:
    """把任意字符串（多半是 zip 文件名）转成合法目录名

    - 去掉扩展名（仅当扩展名是纯字母数字且长度 ≤ 10 时）
    - 保留字符替换为 _
    - 去掉首尾的 . 和空白
    - 截断到 NAME_MAX_LEN
    """
    name = (raw or "").strip()
    # 去掉路径部分
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    # 去掉扩展名
    stem, dot, ext = name.rpartition(".")
    if dot and stem and ext.isalnum() and len(ext) <= 10:
        name = stem
    name = _NAME_FORBIDDEN_RE.sub("_", name)
    name = name.strip().strip(".").strip()
    if len(name) > NAME_MAX_LEN:
        name = name[:NAME_MAX_LEN].rstrip(".")
    return name
