"""testcase 模块共享路径工具

约定（与 workspace 目录约定一致）：
<project.workspace_path>/AI-自动化测试用例/
  ├── {type}/                    # 类型目录（如 web / app / 自定义）
  │   ├── _index.yaml            # 索引：{case_id: {case_path: "{type}/{file}.yaml"}}
  │   └── {subtype}/             # 可选二级目录
  │       └── {case_id}.yaml     # 实际用例 yaml（含 case_id / case_type / case_title / case_content 等）
  └── ...

{type} 目录名允许：英文 / 数字 / 下划线 / 中文（与 function 的 _TYPE_NAME_RE 思路一致）
"""
from pathlib import Path
import re

DIR_NAME = "AI-自动化测试用例"
INDEX_FILE = "_index.yaml"

# 类型名允许：英文/数字/下划线/中文
_TYPE_NAME_RE = re.compile(r"^[A-Za-z0-9_一-龥]+$")


def testcase_root(workspace_path: str) -> Path:
    """返回项目工作空间下的测试用例根目录（不存在不创建，由调用方按需报错）"""
    return Path(workspace_path) / DIR_NAME


def list_type_names(workspace_path: str) -> list[str]:
    """列出 AI-自动化测试用例/ 下的所有子目录（仅含 _TYPE_NAME_RE 合法名）"""
    root = testcase_root(workspace_path)
    if not root.exists() or not root.is_dir():
        return []
    out: list[str] = []
    for p in root.iterdir():
        if p.is_dir() and _TYPE_NAME_RE.match(p.name):
            out.append(p.name)
    return sorted(out)


def type_dir(workspace_path: str, type_name: str) -> Path:
    return testcase_root(workspace_path) / type_name


def index_path(workspace_path: str, type_name: str) -> Path:
    return type_dir(workspace_path, type_name) / INDEX_FILE


def is_valid_type_name(name: str) -> bool:
    return bool(_TYPE_NAME_RE.fullmatch(name))


def case_file_path(workspace_path: str, type_name: str, rel_path: str) -> Path:
    """按 type_dir + rel_path 拼出绝对路径（不做 .. 校验；调用方在 service 中校验）"""
    return type_dir(workspace_path, type_name) / rel_path
