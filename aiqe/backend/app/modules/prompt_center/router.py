"""prompt_center 模块路由：/api/prompts/*

- GET    /prompts          列表
- GET    /prompts/{id}     详情
- POST   /prompts          新增
- PUT    /prompts/{id}     编辑
- DELETE /prompts/{id}     删除
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.prompt_center import service
from app.modules.prompt_center.schemas import PromptCreate, PromptOut, PromptUpdate

router = APIRouter(prefix="/prompts", tags=["prompt_center"])


def _out(row: dict) -> dict:
    """行 → 输出模型"""
    return PromptOut.from_row(row).model_dump()


@router.get("")
def list_prompts(db: Session = Depends(get_db), _user: dict = Depends(get_current_user)):
    """提示词列表"""
    return ok([_out(r) for r in service.list_prompts(db)])


@router.get("/{prompt_id}")
def get_prompt(
    prompt_id: str, db: Session = Depends(get_db), _user: dict = Depends(get_current_user)
):
    """提示词详情"""
    return ok(_out(service.get_prompt(db, prompt_id)))


@router.post("")
def create_prompt(
    req: PromptCreate, db: Session = Depends(get_db), _user: dict = Depends(get_current_user)
):
    """新增提示词"""
    row = service.create_prompt(db, req.model_dump())
    return ok(_out(row), message="新增成功")


@router.put("/{prompt_id}")
def update_prompt(
    prompt_id: str,
    req: PromptUpdate,
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """编辑提示词"""
    row = service.update_prompt(db, prompt_id, req.model_dump(exclude_unset=True))
    return ok(_out(row), message="保存成功")


@router.delete("/{prompt_id}")
def delete_prompt(
    prompt_id: str, db: Session = Depends(get_db), _user: dict = Depends(get_current_user)
):
    """删除提示词"""
    service.delete_prompt(db, prompt_id)
    return ok(message="删除成功")
