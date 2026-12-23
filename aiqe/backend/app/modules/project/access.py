"""项目可见性、成员角色及用户级默认项目。历史项目由超级管理员分配成员。"""
from sqlalchemy import text
from app.core.exceptions import Forbidden, NotFound
from . import service

MANAGERS = {"负责人", "管理员"}
ROLES = ("管理员", "测试开发", "测试人员", "只读")


def admin(user):
    return user["role"] == "超级管理员"


def authorize(db, user, pid, *, write=False, manage=False):
    if admin(user):
        return "管理员"
    role = db.scalar(
        text(
            """
        SELECT m.role FROM project_members m JOIN projects p ON p.id=m.project_id
        WHERE m.project_id=:p AND m.user_id=:u AND p.is_deleted=0 AND p.is_active=1
    """
        ),
        {"p": pid, "u": user["id"]},
    )
    if not role:
        raise Forbidden("当前账号没有该项目的访问权限")
    if manage and role not in MANAGERS:
        raise Forbidden("请联系项目负责人或管理员")
    if write and role == "只读":
        raise Forbidden("只读成员不能执行此操作")
    return role


def visible(db, user):
    rows = db.execute(
        text(
            """
        SELECT p.*, m.role, (SELECT COUNT(*) FROM project_members x WHERE x.project_id=p.id) member_count,
               pref.project_id preferred
        FROM projects p
        LEFT JOIN project_members m ON m.project_id=p.id AND m.user_id=:u
        LEFT JOIN project_preferences pref ON pref.user_id=:u
        WHERE p.is_deleted=0 AND p.is_active=1 AND (m.role IS NOT NULL OR :all_projects=1)
        ORDER BY p.is_default DESC,p.created_at DESC,p.id DESC
    """
        ),
        {"u": user["id"], "all_projects": int(admin(user))},
    ).all()
    items = [service._row_to_dict(r) for r in rows]
    preferred = next((r["id"] for r in items if r["id"] == r["preferred"]), None)
    for item in items:
        if admin(user) and item["role"] != "负责人":
            item["role"] = "管理员"
        if preferred:
            item["is_default"] = item["id"] == preferred
    return sorted(items, key=lambda r: not r["is_default"])


def current(db, user, pid):
    for item in visible(db, user):
        if item["id"] == pid:
            return item
    raise NotFound("项目不存在或已停用")


def prefer(db, uid, pid):
    db.execute(
        text(
            """INSERT INTO project_preferences(user_id,project_id) VALUES(:u,:p)
        ON DUPLICATE KEY UPDATE project_id=:p"""
        ),
        {"u": uid, "p": pid},
    )


def assign_owner(db, uid, pid, preferred):
    db.execute(
        text("INSERT INTO project_members(project_id,user_id,role) VALUES(:p,:u,'负责人')"),
        {"p": pid, "u": uid},
    )
    if preferred:
        prefer(db, uid, pid)
