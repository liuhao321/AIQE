"""项目标准目录初始化。历史文档供执行服务读取。"""
import json
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.core.exceptions import BizException
from app.db.session import get_db
from app.modules.workspace.templates import apply_template, preview
from .access import current

router = APIRouter(prefix="/projects/{project_id}", tags=["project"])
def documents(db, pid, kind):
    rows = db.execute(
        text(
            """SELECT payload,updated_at FROM project_documents
        WHERE project_id=:p AND kind=:k ORDER BY updated_at DESC"""
        ),
        {"p": pid, "k": kind},
    )
    return [dict(json.loads(r.payload), revision=r.updated_at) for r in rows]


@router.get("/initialization")
def plan_setup(project_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    ws = current(db, user, project_id)["workspace_path"]
    if not ws:
        raise BizException("请先配置项目目录")
    return ok(preview(ws, "standard"))


class Setup(BaseModel):
    model_config = {"extra": "forbid"}
    apply: bool = False


@router.post("/initialize")
def initialize(project_id: str, body: Setup, db: Session = Depends(get_db), user=Depends(get_current_user)):
    project = current(db, user, project_id)
    ws = project["workspace_path"]
    if not ws:
        raise BizException("请先配置项目目录")
    rows = preview(ws, "standard")
    created = apply_template(ws, "standard") if body.apply else []
    return ok({"rows": rows, "created": created})
