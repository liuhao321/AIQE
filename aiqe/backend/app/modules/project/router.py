"""project 模块路由：/api/projects/*"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.project import service
from app.modules.project.schemas import ProjectCreate, ProjectUpdate

router = APIRouter(prefix="/projects", tags=["project"])


@router.get("")
def list_projects(db: Session = Depends(get_db), _user: dict = Depends(get_current_user)):
    """项目列表（只返回启用的）"""
    rows = service.list_projects(db)
    # 转 Pydantic 输出（驼峰命名与前端一致）
    from app.modules.project.schemas import ProjectOut
    items = [ProjectOut.from_row(r).model_dump() for r in rows]
    return ok(items)


@router.get("/{project_id}")
def get_project(project_id: str, db: Session = Depends(get_db), _user: dict = Depends(get_current_user)):
    """项目详情"""
    from app.modules.project.schemas import ProjectOut
    p = service.get_project(db, project_id)
    return ok(ProjectOut.from_row(p).model_dump())


@router.post("")
def create_project(req: ProjectCreate, db: Session = Depends(get_db), _user: dict = Depends(get_current_user)):
    """新建项目"""
    from app.modules.project.schemas import ProjectOut
    p = service.create_project(db, req.model_dump())
    return ok(ProjectOut.from_row(p).model_dump(), message="创建成功")


@router.put("/{project_id}")
def update_project(
    project_id: str,
    req: ProjectUpdate,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """更新（默认项目禁止编辑）"""
    from app.modules.project.schemas import ProjectOut
    p = service.update_project(db, project_id, req.model_dump(exclude_unset=True))
    return ok(ProjectOut.from_row(p).model_dump(), message="保存成功")


@router.delete("/{project_id}")
def delete_project(
    project_id: str, db: Session = Depends(get_db), _user: dict = Depends(get_current_user)
):
    """删除（软删除；默认项目禁止删）"""
    service.delete_project(db, project_id)
    return ok(message="删除成功")
