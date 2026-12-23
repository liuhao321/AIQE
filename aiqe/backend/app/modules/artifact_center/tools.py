"""给智能体的产物工具：把文件传上对象存储并给出下载链接

AI 产出报告 / 文档后，用户常常要「发出去给同事看」。
这个工具把工作空间里的文件上传到 MinIO，返回一个带有效期的下载链接。
"""
from __future__ import annotations

import logging

from agentscope.permission import PermissionBehavior, PermissionDecision
from agentscope.tool import FunctionTool

from app.db.session import SessionLocal
from app.modules.artifact_center import service

logger = logging.getLogger("app.artifact_center.tools")

_ALLOW = PermissionDecision(
    behavior=PermissionBehavior.ALLOW,
    message="产物上传由平台托管，自动放行。",
)

_UPLOAD_SCHEMA = {
    "type": "object",
    "properties": {
        "path": {
            "type": "string",
            "description": (
                "要上传的文件（**工作空间内的相对路径**），"
                "例如 AI-自动化测试报告/20261215-xxx/report.html"
            ),
        },
    },
    "required": ["path"],
}


def build_tools(workspace_path: str, project_id: str = "") -> list:
    """构造产物工具（挂给智能体）"""
    if not project_id or not workspace_path:
        return []

    def upload_artifact(path: str) -> str:
        """把工作空间里的一个文件上传到对象存储，返回下载链接。

        什么时候用：产出了一份报告 / 文档，用户要拿去给别人看，
        或者产物太大不适合直接在工作空间里传阅。

        Args:
            path (str): 工作空间内的相对路径。
        """
        db = SessionLocal()
        try:
            item = service.upload_artifact(db, project_id, workspace_path, path)
        except Exception as exc:  # noqa: BLE001 - 把原因说清楚，模型能改道
            return f"上传失败：{exc}"
        finally:
            db.close()
        return (
            f"已上传到对象存储。\n"
            f"- 本地路径：{item['localPath']}\n"
            f"- 对象名：{item['objectName']}\n"
            f"- 大小：{item['size']} 字节\n"
            f"- 下载链接（有时效，发给用户前确认对方尽快打开）：\n  {item['downloadUrl']}"
        )

    return [
        FunctionTool(
            upload_artifact,
            name="UploadArtifact",
            description="把工作空间里的文件上传到对象存储并返回下载链接",
            input_schema=_UPLOAD_SCHEMA,
            permission=_ALLOW,
            is_concurrency_safe=False,
        ),
    ]
