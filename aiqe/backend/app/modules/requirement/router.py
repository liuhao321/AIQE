from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.db.session import get_db
from app.modules.environment.router import _resolve_workspace
from . import service, tree
from .schemas import Requirement, Revision

router = APIRouter(prefix="/requirements", tags=["requirement"],
                   dependencies=[Depends(get_current_user)])


@router.get("")
def list_items(projectId: str, db: Session = Depends(get_db)):
    return ok(service.list_items(_resolve_workspace(db, projectId)))


@router.post("")
def create(body: Requirement, projectId: str, db: Session = Depends(get_db)):
    return ok(service.save(_resolve_workspace(db, projectId), tree.bind(db, projectId, body)))


@router.put("/{item_id}")
def update(item_id: str, body: Revision, projectId: str, db: Session = Depends(get_db)):
    return ok(service.save(_resolve_workspace(db, projectId), tree.bind(db, projectId, body), item_id))
