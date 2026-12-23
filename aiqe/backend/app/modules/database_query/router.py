from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.environment.router import _resolve_workspace
from . import service
from .schemas import Driver, QuerySpec

router = APIRouter(
    prefix="/database-query", tags=["database_query"], dependencies=[Depends(get_current_user)]
)


def workspace(projectId: str, env: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    from app.modules.studio.assets import allow_execution

    allow_execution(db, projectId, user, env)
    return _resolve_workspace(db, projectId)


@router.get("/config")
def config(env: str, driver: Driver, ws: str = Depends(workspace)):
    return ok(service.config_status(ws, env, driver))


@router.get("/catalog")
def catalog(env: str, driver: Driver, table: str = "", ws: str = Depends(workspace)):
    with service.connection(ws, env, driver) as conn:
        return ok(service.catalog(conn, table))


@router.post("/preview")
def preview(body: QuerySpec, driver: Driver):
    return ok(service.preview(body, driver))


@router.post("/select")
def query(
    body: QuerySpec,
    env: str,
    driver: Driver,
    projectId: str,
    ws: str = Depends(workspace),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    from app.modules.studio.assets import event

    detail = f"{env} · {driver} · {body.table} · 第 {body.page} 页"
    try:
        with service.connection(ws, env, driver) as conn:
            result = service.query(conn, body, driver)
    except Exception:
        event(db, projectId, user, "查询失败", detail)
        db.commit()
        raise
    event(db, projectId, user, "数据库查询", detail + f" · {len(result['rows'])} 行")
    db.commit()
    return ok(result)
