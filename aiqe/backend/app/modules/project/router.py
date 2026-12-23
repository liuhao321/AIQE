"""project 模块路由：/api/projects/*"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.project import service, access
from app.core.exceptions import Forbidden, BizException
from sqlalchemy import text
from pydantic import BaseModel, Field
from app.modules.project.schemas import ProjectOut
from app.modules.project.schemas import ProjectCreate, ProjectUpdate

router = APIRouter(prefix="/projects", tags=["project"])


@router.get("")
def list_projects(db: Session = Depends(get_db), _user: dict = Depends(get_current_user)):
    """项目列表（只返回启用的）"""
    rows = access.visible(db, _user)
    # 转 Pydantic 输出（驼峰命名与前端一致）
    from app.modules.project.schemas import ProjectOut

    items = [ProjectOut.from_row(r).model_dump() for r in rows]
    return ok(items)


@router.post("/ensure-default")
def ensure_default(db: Session = Depends(get_db), _user: dict = Depends(get_current_user)):
    """登录时没有可用项目才调用，不写入环境变量和示例业务数据。"""
    from app.modules.project.schemas import ProjectOut

    return ok(ProjectOut.from_row(service.ensure_default_project(db, _user)).model_dump())


@router.get("/{project_id}")
def get_project(project_id: str, db: Session = Depends(get_db), _user: dict = Depends(get_current_user)):
    """项目详情"""
    from app.modules.project.schemas import ProjectOut

    p = access.current(db, _user, project_id)
    return ok(ProjectOut.from_row(p).model_dump())


@router.post("")
def create_project(
    req: ProjectCreate, db: Session = Depends(get_db), _user: dict = Depends(get_current_user)
):
    """新建项目"""
    from app.modules.project.schemas import ProjectOut

    created = service.create_project(db, req.model_dump(), _user["id"])
    p = access.current(db, _user, created["id"])
    return ok(ProjectOut.from_row(p).model_dump(), message="创建成功")


@router.post("/{project_id}/set-default")
def set_default_project(
    project_id: str, db: Session = Depends(get_db), _user: dict = Depends(get_current_user)
):
    from app.modules.project.schemas import ProjectOut

    access.current(db, _user, project_id)
    access.prefer(db, _user["id"], project_id)
    db.commit()
    project = access.current(db, _user, project_id)
    return ok(ProjectOut.from_row(project).model_dump(), message="已设为默认项目")


@router.put("/{project_id}")
def update_project(
    project_id: str,
    req: ProjectUpdate,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """更新项目资料，保留创建时分配的目录。"""
    previous = access.current(db, _user, project_id)
    p = service.update_project(db, project_id, req.model_dump(exclude_unset=True), previous["is_default"])
    if p["is_active"]:
        p = access.current(db, _user, project_id)
    return ok(ProjectOut.from_row(p).model_dump(), message="保存成功")


@router.delete("/{project_id}")
def delete_project(project_id: str, db: Session = Depends(get_db), _user: dict = Depends(get_current_user)):
    """删除（软删除；默认项目禁止删）"""
    previous = access.current(db, _user, project_id)
    service.delete_project(db, project_id, previous["is_default"])
    return ok(message="删除成功")


class Member(BaseModel):
    username: str = Field(min_length=1, max_length=20)
    role: str


@router.get("/{project_id}/members")
def members(project_id: str, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    access.current(db, user, project_id)
    rows = db.execute(
        text(
            """
        SELECT u.id,u.username,u.name,m.role FROM project_members m JOIN users u ON m.user_id=u.id
        WHERE m.project_id=:p ORDER BY (m.role='负责人') DESC,u.name
    """
        ),
        {"p": project_id},
    ).mappings()
    return ok([dict(r) for r in rows])


def require_member_admin(user=Depends(get_current_user)):
    if user["username"] != "admin":
        raise Forbidden("只有 admin 账号可以维护项目成员")
    return user


@router.get("/{project_id}/member-options", dependencies=[Depends(require_member_admin)])
def member_options(project_id: str, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    access.authorize(db,user,project_id,manage=True)
    access.current(db,user,project_id)
    rows=db.execute(text("""
        SELECT u.id,u.username,u.name FROM users u
        WHERE u.status='enabled' AND u.role!='超级管理员'
          AND NOT EXISTS (SELECT 1 FROM project_members m
                          WHERE m.project_id=:p AND m.user_id=u.id)
        ORDER BY u.name,u.username
    """),{"p":project_id}).mappings()
    return ok([dict(row) for row in rows])


@router.put("/{project_id}/members", dependencies=[Depends(require_member_admin)])
def put_member(
    project_id: str, body: Member, db: Session = Depends(get_db), user: dict = Depends(get_current_user)
):
    access.current(db, user, project_id)
    if body.role not in access.ROLES:
        raise BizException("请选择有效的成员角色")
    uid = db.scalar(
        text("SELECT id FROM users WHERE username=:n AND status='enabled' AND role!='超级管理员'"), {"n": body.username.strip()}
    )
    if not uid:
        raise BizException("请选择已启用的普通账号，超级管理员已拥有全部项目权限")
    params = {"p": project_id, "u": uid, "r": body.role}
    if (
        db.scalar(text("SELECT role FROM project_members WHERE project_id=:p AND user_id=:u"), params)
        == "负责人"
    ):
        raise Forbidden("不能修改负责人的角色")
    if uid == user["id"] and not access.admin(user):
        raise Forbidden("不能修改自己的管理权限")
    db.execute(
        text(
            """INSERT INTO project_members(project_id,user_id,role) VALUES(:p,:u,:r)
                    ON DUPLICATE KEY UPDATE role=IF(role='负责人',role,:r)"""
        ),
        params,
    )
    db.commit()
    return ok(message="成员已保存")


@router.delete("/{project_id}/members/{uid}", dependencies=[Depends(require_member_admin)])
def remove_member(
    project_id: str, uid: str, db: Session = Depends(get_db), user: dict = Depends(get_current_user)
):
    if uid == user["id"]:
        raise Forbidden("不能移除自己")
    params = {"p": project_id, "u": uid}
    result = db.execute(
        text(
            """DELETE FROM project_members WHERE project_id=:p
                            AND user_id=:u AND role!='负责人'"""
        ),
        params,
    )
    if not result.rowcount:
        raise BizException("负责人不能移除或成员已不存在")
    db.execute(text("DELETE FROM project_preferences WHERE user_id=:u AND project_id=:p"), params)
    db.commit()
    return ok(message="成员已移除")
