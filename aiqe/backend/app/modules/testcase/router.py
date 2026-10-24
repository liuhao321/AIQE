"""testcase 模块路由：/api/testcases/*

- GET    /testcases/types?projectId=              列类型目录
- GET    /testcases?projectId=&type=web            列指定类型下的用例
- GET    /testcases/{case_id}?projectId=&type=web  单个用例的完整 yaml（编辑器用）
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.environment.router import _resolve_workspace
from app.modules.testcase import service

router = APIRouter(prefix="/testcases", tags=["testcase"])


@router.get("/types")
def list_types(
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    return ok(service.list_types(ws))


@router.get("")
def list_cases(
    projectId: str = Query(..., description="项目 id"),
    type: str = Query(..., description="测试用例类型（与 AI-自动化测试用例/ 下的子目录同名）"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    return ok(service.list_cases(ws, type))


@router.get("/{case_id}")
def get_case(
    case_id: str,
    projectId: str = Query(..., description="项目 id"),
    type: str = Query(..., description="测试用例类型"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    return ok(service.get_case_detail(ws, type, case_id))
