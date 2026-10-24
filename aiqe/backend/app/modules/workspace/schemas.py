"""workspace 模块 Pydantic schemas"""
from typing import Optional

from pydantic import BaseModel, Field


class WorkspaceDirEntry(BaseModel):
    name: str
    path: str


class WorkspaceFirstLevel(BaseModel):
    name: str
    path: str
    children: list[WorkspaceDirEntry] = Field(default_factory=list)


class WorkspaceScanOut(BaseModel):
    """扫描结果（service.scan_workspace 返回的 dict 也兼容此 schema）"""
    workspacePath: str
    exists: bool
    firstLevel: list[WorkspaceFirstLevel] = Field(default_factory=list)


class WorkspaceInitOut(BaseModel):
    workspacePath: str
    created: list[str] = Field(default_factory=list)
    total: int = 0


class WorkspaceRootOut(BaseModel):
    root: str
    presets: list[str]


# ============================================================
# 文件树（递归）+ 文件读取
# ============================================================

class FileTreeNode(BaseModel):
    """文件树节点（递归结构）

    - type: 'dir' | 'file'
    - extension: 文件扩展名（小写，无点）；目录为空字符串
    - parentPath: 相对工作空间的父路径（首层为空字符串）
    - children: 子节点；文件为空列表
    """
    name: str
    type: str = Field(..., description="dir | file")
    extension: str = ""
    parentPath: str = ""
    children: list["FileTreeNode"] = Field(default_factory=list)


FileTreeNode.model_rebuild()


class FileTreeOut(BaseModel):
    workspacePath: str
    path: str = ""
    nodes: list[FileTreeNode] = Field(default_factory=list)


class ProjectFileOut(BaseModel):
    """读取项目工作空间内单文件的响应"""
    name: str
    path: str
    size: int
    modifiedAt: int
    extension: str = ""
    isText: bool
    content: str
    encoding: str  # "utf-8" | "base64"


# ============================================================
# 文件夹 / 文件 的增删改（零侵入，新增）
# ============================================================

class WorkspaceCreateDirIn(BaseModel):
    parentPath: str = Field(default="", description="父目录相对工作空间路径")
    name: str = Field(..., min_length=1, max_length=100, description="新建目录名")


class WorkspaceCreateFileIn(BaseModel):
    parentPath: str = Field(default="", description="父目录相对工作空间路径")
    name: str = Field(..., min_length=1, max_length=100, description="新建文件名（无扩展名自动补 .md）")
    content: Optional[str] = Field(default=None, description="可选初始内容；为空时使用 Markdown 模板")


class WorkspaceRenameIn(BaseModel):
    path: str = Field(..., description="工作空间内相对路径（dir 或 file）")
    newName: str = Field(..., min_length=1, max_length=100, description="新名称（含扩展名）")


class WorkspaceMoveIn(BaseModel):
    path: str = Field(..., description="工作空间内相对路径（dir 或 file）")
    targetDir: str = Field(default="", description="目标目录的相对路径；空字符串表示工作空间根")


class WorkspaceSaveFileIn(BaseModel):
    path: str = Field(..., description="工作空间内相对路径")
    content: str = Field(..., description="新内容（utf-8）")


class WorkspaceItemOut(BaseModel):
    """通用单项结果（创建/重命名/移动/删除/保存共用）"""
    path: str = Field(..., description="操作后的相对路径")
    name: str = Field(..., description="操作后的名称")
    type: str = Field(..., description="dir | file")
    size: int = Field(default=0, description="文件字节数（目录为 0）")
    modifiedAt: int = Field(default=0, description="毫秒时间戳")