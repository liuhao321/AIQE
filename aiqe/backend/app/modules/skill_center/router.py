"""skill_center 模块路由：/api/skills/*

- GET    /skills                    列表（当前项目 .aiqe/skills 下的所有 Skill）
- GET    /skills/{name}             详情（正文 / 全文 / frontmatter）
- POST   /skills                    新增（建目录 + 生成 SKILL.md）
- PUT    /skills/{name}             保存（改说明 + 正文，写回 SKILL.md）
- DELETE /skills/{name}             删除（整个 Skill 目录）
- POST   /skills/upload             上传技能包（zip，multipart/form-data）

所有接口都按 projectId 定位「当前项目工作空间」，因此天然是项目隔离的。
"""
from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.environment.router import _resolve_workspace
from app.modules.skill_center import service
from app.modules.skill_center.schemas import (
    SkillCreate,
    SkillDetailOut,
    SkillOut,
    SkillUpdate,
)

router = APIRouter(prefix="/skills", tags=["skill_center"])


@router.get("")
def list_skills(
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """列出当前项目 .aiqe/skills 下的所有 Skill"""
    ws = _resolve_workspace(db, projectId)
    return ok([SkillOut.from_dict(x).model_dump() for x in service.list_skills(ws)])


@router.post("/upload")
async def upload_skill_package(
    projectId: str = Query(..., description="项目 id"),
    file: UploadFile = File(..., description="技能包 zip 文件"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """上传技能包（zip）并解压到当前项目的 .aiqe/skills 下"""
    ws = _resolve_workspace(db, projectId)
    data = await file.read()
    items = service.upload_skill_package(ws, file.filename or "", data)
    return ok(
        [SkillOut.from_dict(x).model_dump() for x in items],
        message=f"已导入 {len(items)} 个技能",
    )


@router.get("/{name}")
def get_skill(
    name: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """读取单个 Skill（正文 / 全文 / frontmatter）"""
    ws = _resolve_workspace(db, projectId)
    return ok(SkillDetailOut.from_dict(service.get_skill(ws, name)).model_dump())


@router.post("")
def create_skill(
    req: SkillCreate,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """新增 Skill（在 .aiqe/skills 下建目录 + 生成带描述的 SKILL.md）"""
    ws = _resolve_workspace(db, projectId)
    item = service.create_skill(ws, req.name, req.description, req.content)
    return ok(SkillOut.from_dict(item).model_dump(), message="创建成功")


@router.put("/{name}")
def update_skill(
    name: str,
    req: SkillUpdate,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """保存 Skill（把说明 + 正文写回该目录下的 SKILL.md）"""
    ws = _resolve_workspace(db, projectId)
    item = service.update_skill(ws, name, req.description, req.content)
    return ok(SkillDetailOut.from_dict(item).model_dump(), message="已保存")


@router.delete("/{name}")
def delete_skill(
    name: str,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """删除 Skill（整个目录）"""
    ws = _resolve_workspace(db, projectId)
    service.delete_skill(ws, name)
    return ok(message="删除成功")
