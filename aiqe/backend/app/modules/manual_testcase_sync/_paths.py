"""manual_testcase_sync 模块路径工具

约定：
<project.workspace_path>/AI-测试用例/
  └── <模块名>/
      └── <md-file>.md          # 手工测试用例文档；每个 md 可能含多个 ## <title> 用例

<project.workspace_path>/AI-自动化测试用例/
  └── {api|app|web|ui}/        # 同步后目标类型目录
      ├── _index.yaml           # 索引：{case_id: {case_id, case_path, case_type, case_priority, case_title, updated_at}}
      └── <模块名>/
              └── <case_id>.yaml  # 单个用例 yaml
"""
from pathlib import Path

MANUAL_DIR_NAME = "AI-测试用例"
AUTO_DIR_NAME = "AI-自动化测试用例"
INDEX_FILE = "_index.yaml"
YAML_EXT = ".yaml"

# target_type 允许：api / app / web / ui
_TARGET_TYPES = ("api", "app", "web", "ui")


def manual_root(workspace_path: str) -> Path:
    return Path(workspace_path) / MANUAL_DIR_NAME


def auto_root(workspace_path: str) -> Path:
    return Path(workspace_path) / AUTO_DIR_NAME


def auto_type_dir(workspace_path: str, target_type: str) -> Path:
    if target_type not in _TARGET_TYPES:
        raise ValueError(f"invalid target_type: {target_type!r}")
    return auto_root(workspace_path) / target_type


def auto_index_path(workspace_path: str, target_type: str) -> Path:
    return auto_type_dir(workspace_path, target_type) / INDEX_FILE


def module_case_path(workspace_path: str, target_type: str, module_name: str, case_id: str) -> Path:
    return auto_type_dir(workspace_path, target_type) / module_name / f"{case_id}{YAML_EXT}"


def is_valid_target_type(t: str) -> bool:
    return t in _TARGET_TYPES