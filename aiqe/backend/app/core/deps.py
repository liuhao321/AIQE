"""FastAPI 公共依赖：get_db、get_current_user"""
from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from app.core.exceptions import Unauthorized
from app.core.security import decode_token
from app.db.session import get_db
from app.modules.auth.service import get_user_by_id


def get_current_user(
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> dict:
    """从 Authorization: Bearer <token> 解析当前用户

    返回用户 dict（不含 password_hash）；失败抛 Unauthorized
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise Unauthorized("未登录或登录已失效")

    token = authorization.split(" ", 1)[1].strip()
    payload = decode_token(token)
    if not payload or "sub" not in payload:
        raise Unauthorized("Token 无效或已过期")

    user = get_user_by_id(db, payload["sub"])
    if not user:
        raise Unauthorized("用户不存在")
    if user.get("status") == "disabled":
        raise Unauthorized("账号已被禁用")
    from app.modules.project.access import authorize, admin
    from app.core.exceptions import Forbidden
    path = request.url.path
    writing = request.method not in ("GET", "HEAD", "OPTIONS")
    if path.startswith("/api/users") and writing and not admin(user):
        raise Forbidden("仅超级管理员可维护系统用户")
    if path.startswith("/api/record-center") and not admin(user):
        raise Forbidden("旧版主机录制仅限超级管理员使用")
    ids = {request.path_params.get("project_id"), request.query_params.get("projectId"),
           request.query_params.get("project_id")}
    for pid in filter(None, ids):
        personal = path.endswith("/set-default") and path.startswith("/api/projects/")
        manage = writing and (path.startswith("/api/projects/") or path.startswith("/api/environments"))
        # authorize returns the visible project row.  Older callers passed a
        # ``write`` keyword, but access.authorize now derives write access
        # from the endpoint and only accepts the management check.
        access = authorize(db, user, pid, manage=manage and not personal)
        role = access.get("role")
        if role == "只读" and path.startswith(("/api/env-vars", "/api/database-query/")):
            raise Forbidden("只读成员无权访问环境值或数据库")
        if role == "只读" and path.startswith("/api/workspaces/") and path.endswith(("/raw","/file","/download")):
            from pathlib import Path
            from app.modules.project.service import get_project
            from app.modules.workspace.service import safe_join
            root = Path(get_project(db,pid)["workspace_path"]).resolve()
            target = safe_join(str(root),request.query_params.get("path",""))
            parts = target.relative_to(root).parts
            if not parts or parts[0].casefold()=="ai-环境变量" or parts[0].startswith("."):
                raise Forbidden("只读成员无权读取此目录")
    return user
