"""function 模块路由：/api/functions/*
- /functions/types                  类型列表（GET）/新增（POST）
- /functions/types/{type}           重命名（PUT）/删除（DELETE）
- /functions                        函数列表（GET）
- /functions/{code}                 函数详情（GET）/更新（PUT）/删除（DELETE）
- /functions/{code}/toggle          切换启用/禁用
"""
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.core.exceptions import BizException
from app.db.session import get_db
from app.modules.environment.router import _resolve_workspace
from app.modules.function import service
from app.modules.function.schemas import (
    FunctionCreate,
    FunctionUpdate,
    TypeCreate,
    TypeRename,
)

router = APIRouter(prefix="/functions", tags=["function"])


# ---------- 类型 ----------
@router.get("/types")
def list_types(
    projectId: str = Query(...),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    return ok(service.list_types(ws))


@router.post("/types")
def create_type(
    req: TypeCreate,
    projectId: str = Query(...),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    data = service.create_type(ws, req.name)
    return ok(data, message="类型创建成功")


@router.put("/types/{type_name}")
def rename_type(
    type_name: str,
    req: TypeRename,
    projectId: str = Query(...),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    data = service.rename_type(ws, type_name, req.name)
    return ok(data, message="重命名成功")


@router.delete("/types/{type_name}")
def delete_type(
    type_name: str,
    projectId: str = Query(...),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    data = service.delete_type(ws, type_name)
    return ok(data, message="类型已删除")


# ---------- 函数 ----------
def _strip(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


@router.get("")
def list_functions(
    projectId: str = Query(...),
    type: str | None = Query(None, description="按类型筛选"),
    keyword: str | None = Query(None, description="关键字搜索 code/name/description"),
    includeDisabled: bool = Query(True, description="是否含禁用函数"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    items = service.list_functions(
        ws,
        type_filter=_strip(type),
        keyword=_strip(keyword),
        include_disabled=includeDisabled,
    )
    return ok(items)


@router.get("/{code}")
def get_function(
    code: str,
    projectId: str = Query(...),
    type: str = Query(..., description="函数所在类型（必填）"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    return ok(service.get_function(ws, type, code))


@router.post("")
def create_function(
    req: FunctionCreate,
    projectId: str = Query(...),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    data = service.create_function(
        ws,
        code=req.code,
        type_name=req.type,
        name=req.name,
        description=req.description,
        enabled=req.enabled,
        language=req.language,
        inputs=req.inputs,
        outputs=req.outputs,
        code_body=req.codeBody,
    )
    return ok(data, message="创建成功")


@router.put("/{code}")
def update_function(
    code: str,
    req: FunctionUpdate,
    projectId: str = Query(...),
    type: str = Query(..., description="函数当前所在类型"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    data = service.update_function(
        ws,
        code=code,
        type_name=type,
        name=req.name,
        description=req.description,
        enabled=req.enabled,
        language=req.language,
        new_type=req.type,
        inputs=req.inputs,
        outputs=req.outputs,
        code_body=req.codeBody,
    )
    return ok(data, message="更新成功")


@router.delete("/{code}")
def delete_function(
    code: str,
    projectId: str = Query(...),
    type: str = Query(..., description="函数所在类型"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    service.delete_function(ws, type, code)
    return ok(message="删除成功")


@router.post("/{code}/toggle")
def toggle_function(
    code: str,
    projectId: str = Query(...),
    type: str = Query(..., description="函数所在类型"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    ws = _resolve_workspace(db, projectId)
    data = service.toggle_function(ws, type, code)
    return ok(data, message="切换成功")


@router.post("/{code}/test")
async def test_function(
    code: str,
    request: Request,
    projectId: str = Query(...),
    type: str = Query(..., description="函数所在类型"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """在子进程里安全执行函数（5 秒超时），返回执行结果"""
    ws = _resolve_workspace(db, projectId)
    raw = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    if not isinstance(raw, dict):
        raw = {}
    data = service.test_function(
        ws,
        type_name=type,
        code=code,
        env_ctx=raw.get("envCtx", {}),
        params=raw.get("params", {}),
        inputs=raw.get("inputs"),
    )
    return ok(data, message="执行完成")


@router.post("/{code}/execute")
async def execute_function(
    code: str,
    request: Request,
    projectId: str = Query(...),
    type: str = Query(..., description="函数所在类型"),
    envKey: str | None = Query(None, description="环境标识（env_key），不传则不注入环境变量"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """按项目维度执行函数（5 秒超时）

    body: { params: {key: value}, inputs: [{...}], runUnitTest: bool }
    注入：envKey 对应环境的全部变量会被打包为 _context(JSON 字符串) 传入 execute
    返回：{ok, result, stdout, stderr, error, envKey, envVars, timedOut}
    """
    ws = _resolve_workspace(db, projectId)
    raw = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    if not isinstance(raw, dict):
        raw = {}
    data = service.execute_function(
        ws,
        type_name=type,
        code=code,
        env_key=envKey,
        params=raw.get("params", {}),
        inputs=raw.get("inputs"),
    )
    return ok(data, message="执行完成")
