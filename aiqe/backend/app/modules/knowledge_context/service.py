"""knowledge_context 模块业务逻辑：把「选中的知识库文件夹」变成给智能体的注入指令

流程：

    前端勾选（相对「AI-知识库」根的路径）
        → resolve_folders()   安全解析成绝对路径（越界 / 不存在 / 不是文件夹 → 跳过）
        → build_injection()   拼成一段中文指令
        → 追加到用户消息后面，一并发给智能体

**注入的是文件夹路径，不是内容** —— 智能体自己去 Read 那些文件
（不做向量化 / 不建索引 / 不分块）。

路径安全：复用 knowledge 模块的 kb_safe_join（底层是 workspace.service.safe_join），
绝对路径 / `..` 穿越 / 越出知识库根，一律拒绝。
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from app.core.exceptions import BizException
from app.modules.knowledge import service as knowledge_service

logger = logging.getLogger("app.chat")

# 一次最多注入多少个知识库文件夹（防止提示词被撑爆）
MAX_KB_FOLDERS = 20


# ============================================================
# 路径解析
# ============================================================

def resolve_folders(
    workspace_path: str,
    rel_paths: list[str] | None,
) -> list[dict[str, Any]]:
    """把「知识库内的相对路径」解析成「可注入的文件夹」列表

    入参 rel_paths 是前端勾选的路径，**相对「AI-知识库」根**：

    - `""`            → 知识库根目录（整个知识库）
    - `"需求文档知识库"` → 知识库下的一个文件夹
    - `"接口/后端"`     → 知识库下的嵌套文件夹

    返回（每个一项）：

    ```python
    {"name": "需求文档知识库",
     "path": "需求文档知识库",              # 相对知识库根（回显用）
     "absPath": "D:/.../AI-知识库/需求文档知识库"}  # 给智能体读文件用
    ```

    规则：

    - **非法路径直接跳过**（不抛异常）：绝对路径 / `..` 穿越 / 越出知识库根 /
      目标不存在 / 目标不是文件夹 —— 都不该打断对话（文件夹可能刚被删掉）
    - 知识库根目录不存在时返回空列表，**不创建**它（对话不该顺手建目录）
    - 重复路径只保留一次
    """
    if not workspace_path or not rel_paths:
        return []

    # 知识库根不存在 → 没有东西可注入，也不建目录
    kb_root = Path(workspace_path) / knowledge_service.KB_ROOT
    if not kb_root.is_dir():
        return []

    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in rel_paths[:MAX_KB_FOLDERS]:
        rel = knowledge_service.normalize_rel(raw)
        if rel in seen:
            continue
        try:
            target = knowledge_service.kb_safe_join(workspace_path, rel)
        except BizException:
            logger.warning("[chat] 知识库路径非法，已忽略: %s", raw)
            continue
        if not target.is_dir():
            logger.warning("[chat] 知识库路径不存在或不是文件夹，已忽略: %s", rel)
            continue

        seen.add(rel)
        out.append({
            "name": target.name,
            "path": rel,
            # 统一用正斜杠：Windows 上反斜杠在提示词里容易被模型读岔
            "absPath": target.as_posix(),
        })
    return out


# ============================================================
# 注入指令
# ============================================================

def build_injection(folders: list[dict[str, Any]]) -> str:
    """拼出追加到用户消息后面的注入指令

    格式（与产品约定一致）：

    ```
    任务执行需要参考以下知识库内容：
        1. D:/.../AI-知识库/需求文档知识库
        2. D:/.../AI-知识库/接口文档知识库
    请优先读取并依据上述知识库中的相关内容完成任务；引用结论时注明来源文件。
    ```

    没有选中任何文件夹时返回空串（= 不注入，行为与原来完全一致）。
    """
    if not folders:
        return ""

    lines = "\n".join(
        f"    {i}. {f['absPath']}"
        for i, f in enumerate(folders, 1)
    )
    return (
        "任务执行需要参考以下知识库内容：\n"
        f"{lines}\n"
        "请优先读取并依据上述知识库中的相关内容完成任务；引用结论时注明来源文件。"
    )
