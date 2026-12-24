from sqlalchemy import text
from app.core.exceptions import Forbidden, NotFound
ROLES={'owner','admin','member','viewer'}
def admin(user): return user.get('role') in ('超级管理员','admin') or user.get('username')=='admin'
def visible(db,user):
    if admin(user):
        rows=db.execute(text("SELECT p.*, COALESCE(pm.role,'owner') AS role, (SELECT COUNT(*) FROM project_members x WHERE x.project_id=p.id) AS member_count FROM projects p LEFT JOIN project_members pm ON pm.project_id=p.id AND pm.user_id=:uid WHERE p.is_active=1 AND p.is_deleted=0 ORDER BY p.is_default DESC,p.created_at"),{'uid':user['id']}).mappings().all()
    else:
        rows=db.execute(text("SELECT p.*,pm.role,(SELECT COUNT(*) FROM project_members x WHERE x.project_id=p.id) AS member_count FROM projects p JOIN project_members pm ON pm.project_id=p.id AND pm.user_id=:uid WHERE p.is_active=1 AND p.is_deleted=0 ORDER BY p.is_default DESC,p.created_at"),{'uid':user['id']}).mappings().all()
    return [dict(r) for r in rows]
def assign_owner(db,user_id,project_id,make_default=False):
    db.execute(text("INSERT INTO project_members(project_id,user_id,role) VALUES (:p,:u,'owner') ON DUPLICATE KEY UPDATE role='owner'"),{'p':project_id,'u':user_id})
    if make_default: db.execute(text("UPDATE projects SET is_default=0 WHERE is_default=1"))
def current(db,user,project_id):
    rows=[r for r in visible(db,user) if r['id']==project_id]
    if not rows: raise NotFound('项目不存在或无权限')
    return rows[0]
def authorize(db,user,project_id,manage=False,write=False):
    row=current(db,user,project_id)
    if manage and not (admin(user) or row.get('role') in ('owner','admin')): raise Forbidden('无项目管理权限')
    return row
def prefer(db,user_id,project_id):
    db.execute(text("INSERT INTO project_preferences(user_id,project_id) VALUES (:u,:p) ON DUPLICATE KEY UPDATE project_id=:p"),{'u':user_id,'p':project_id})
