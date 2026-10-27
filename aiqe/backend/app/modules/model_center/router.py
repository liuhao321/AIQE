"""model_center 模块路由：/api/models/*

- GET    /models                  列表
- GET    /models/providers        接口类型下拉选项
- GET    /models/{id}             详情
- POST   /models                  新增
- PUT    /models/{id}             编辑
- DELETE /models/{id}             删除
- POST   /models/{id}/default     设为默认（同 provider 的其它记录自动取消默认）
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.model_center import service
from app.modules.model_center.schemas import ModelCreate, ModelOut, ModelUpdate

router = APIRouter(prefix="/models", tags=["model_center"])


def _out(row: dict) -> dict:
    """行 → 输出模型（Key 只给脱敏串）"""
    return ModelOut.from_row(row, service.mask_api_key(row.get("api_key"))).model_dump()


@router.get("")
def list_models(db: Session = Depends(get_db), _user: dict = Depends(get_current_user)):
    """模型配置列表"""
    rows = service.list_models(db)
    return ok([_out(r) for r in rows])


@router.get("/providers")
def list_providers(_user: dict = Depends(get_current_user)):
    """接口类型下拉选项"""
    return ok(service.list_providers())


@router.get("/{model_id}")
def get_model(model_id: str, db: Session = Depends(get_db), _user: dict = Depends(get_current_user)):
    """模型配置详情"""
    return ok(_out(service.get_model(db, model_id)))


@router.post("")
def create_model(
    req: ModelCreate, db: Session = Depends(get_db), _user: dict = Depends(get_current_user)
):
    """新增模型配置"""
    row = service.create_model(db, req.model_dump())
    return ok(_out(row), message="新增成功")


@router.put("/{model_id}")
def update_model(
    model_id: str,
    req: ModelUpdate,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """编辑模型配置（api_key 传空 = 保持原值）"""
    row = service.update_model(db, model_id, req.model_dump(exclude_unset=True))
    return ok(_out(row), message="保存成功")


@router.delete("/{model_id}")
def delete_model(
    model_id: str, db: Session = Depends(get_db), _user: dict = Depends(get_current_user)
):
    """删除模型配置"""
    service.delete_model(db, model_id)
    return ok(message="删除成功")


@router.post("/{model_id}/default")
def set_default_model(
    model_id: str, db: Session = Depends(get_db), _user: dict = Depends(get_current_user)
):
    """设为默认（同 provider 的其它记录自动取消默认）"""
    row = service.set_default(db, model_id)
    return ok(_out(row), message="已设为默认")
