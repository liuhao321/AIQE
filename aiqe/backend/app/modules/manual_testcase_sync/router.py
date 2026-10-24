"""manual_testcase_sync 模块路由：/api/manual-testcases/*

- POST /manual-testcases/sync?projectId=...   同步一条手工用例到 AI-自动化测试用例/{type}/{module}/{case_id}.yaml + _index.yaml
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.environment.router import _resolve_workspace
from app.modules.manual_testcase_sync import service
from app.modules.manual_testcase_sync.schemas import SyncRequest

router = APIRouter(prefix="/manual-testcases", tags=["manual_testcase_sync"])


@router.post("/sync")
def sync_manual_case(
    req: SyncRequest,
    projectId: str = Query(..., description="项目 id"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """同步一条手工用例到自动化用例目录；返回是否首次新增 / 覆盖更新"""
    ws = _resolve_workspace(db, projectId)
    data = service.sync_manual_to_automation(
        ws, req.sourceType, req.moduleName, req.case,
    )
    msg = (
        f'已更新同步到 AI-自动化测试用例/{data["target_type"]}/{data["module_name"]}/'
        if data["updated"]
        else f'已同步到 AI-自动化测试用例/{data["target_type"]}/{data["module_name"]}/'
    )
    return ok(data, message=msg)