"""function 模块的共享路径工具

约定（AIQE_DYNAMIC_FUNCTION_META 格式）：
<project.workspace_path>/AI-动态函数管理/
  ├── <type>/                         # 类型文件夹
  │   └── <code>.py                   # 真实代码文件
  │                                  # 第一行 = 元信息注释：
  │                                  # # AIQE_DYNAMIC_FUNCTION_META {json}
  │                                  # execute(**kwargs) 是用户实现的入口
  └── ...

类型文件夹名规则：英文/数字/下划线/中文（用户可自定义名称）
函数代码（文件名）：仅允许英文/数字/下划线
"""
from __future__ import annotations

import re
from pathlib import Path

FUNC_ROOT = "AI-动态函数管理"
META_PREFIX = "# AIQE_DYNAMIC_FUNCTION_META"
PY_EXT = ".py"

# 类型名允许：中文 / 英文 / 数字 / 下划线
_TYPE_NAME_RE = re.compile(r"^[A-Za-z0-9_一-龥]+$")
# 函数代码：仅英文/数字/下划线
_FUNC_CODE_RE = re.compile(r"^[A-Za-z0-9_]+$")


def func_root(workspace_path: str) -> Path:
    p = Path(workspace_path) / FUNC_ROOT
    p.mkdir(parents=True, exist_ok=True)
    return p


def type_dir(workspace_path: str, type_name: str) -> Path:
    p = func_root(workspace_path) / type_name
    p.mkdir(parents=True, exist_ok=True)
    return p


def py_path(workspace_path: str, type_name: str, code: str) -> Path:
    return type_dir(workspace_path, type_name) / f"{code}{PY_EXT}"


def list_types(workspace_path: str) -> list[str]:
    root = func_root(workspace_path)
    return sorted(p.name for p in root.iterdir() if p.is_dir())


def list_codes(workspace_path: str, type_name: str) -> list[str]:
    """列出某类型下的所有函数 code（仅看 .py 文件名）"""
    tdir = type_dir(workspace_path, type_name)
    codes: set[str] = set()
    if not tdir.exists():
        return []
    for p in tdir.iterdir():
        if not p.is_file():
            continue
        if p.name.endswith(PY_EXT) and not p.name.startswith("__"):
            codes.add(p.name[: -len(PY_EXT)])
    return sorted(codes)


def is_valid_type_name(name: str) -> bool:
    return bool(_TYPE_NAME_RE.fullmatch(name))


def is_valid_func_code(code: str) -> bool:
    return bool(_FUNC_CODE_RE.fullmatch(code))
