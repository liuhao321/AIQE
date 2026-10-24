"""automation_flow 模块共享路径工具

约定（与 Part4 风格保持一致）：
<project.workspace_path>/AI-自动化测试编排/
  └── {uuid_v4}.yaml  # 文件名（不含 .yaml）就是 case_flow.id
                     # 文件 body 是 Phase1 参考格式的精简版：
                     #   { name, priority, tags, description, case_flows }
"""
from pathlib import Path

DIR_NAME = "AI-自动化测试编排"
YAML_EXT = ".yaml"

# 默认字段：新建空编排时使用
DEFAULT_PRIORITY = "medium"


def flow_root(workspace_path: str) -> Path:
    """返回项目工作空间下的编排目录（不存在则创建）"""
    p = Path(workspace_path) / DIR_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


def list_flow_file_paths(workspace_path: str) -> list[Path]:
    """列出编排目录下所有 .yaml 文件，按更新时间倒序"""
    root = flow_root(workspace_path)
    items = [p for p in root.iterdir() if p.is_file() and p.name.lower().endswith(YAML_EXT)]
    items.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return items


def flow_file_path(workspace_path: str, flow_id: str) -> Path:
    """根据 id（不含 .yaml）拼出 yaml 文件绝对路径（不创建）"""
    return flow_root(workspace_path) / f"{flow_id}{YAML_EXT}"
