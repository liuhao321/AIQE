"""用例目录树：菜单 → 模块 → 功能（最多三级）。在用例管理维护，手工用例按 nodeId 绑定。"""
import json
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.core.exceptions import BizException, Conflict, NotFound
from app.db.session import SessionLocal, get_db
from app.modules.environment.router import _resolve_workspace
from app.modules.project.access import authorize, current
from app.modules.workspace import versions

router = APIRouter(prefix="/case-tree", tags=["case_tree"],
                   dependencies=[Depends(get_current_user)])
KIND = "case_tree"
DOC = "tree"
MAX_DEPTH = 3


class NodeIn(BaseModel):
    model_config = {"str_strip_whitespace": True, "extra": "forbid"}
    parentId: str = Field(default="", max_length=40)
    name: str = Field(min_length=1, max_length=60)


class NodeRename(BaseModel):
    model_config = {"str_strip_whitespace": True, "extra": "forbid"}
    name: str = Field(min_length=1, max_length=60)


def read_nodes(db, pid):
    row = db.execute(text("SELECT payload,updated_at FROM project_documents WHERE project_id=:p AND kind=:k AND doc_id=:i"),
                     dict(p=pid, k=KIND, i=DOC)).first()
    if not row:
        return [], 0
    try:
        return json.loads(row.payload).get("nodes", []), row.updated_at
    except ValueError:
        return [], row.updated_at


def write_nodes(db, pid, nodes, previous):
    stamp = max(int(time.time() * 1000), previous + 1)
    data = json.dumps({"nodes": nodes}, ensure_ascii=False)
    if previous:
        result = db.execute(text("""UPDATE project_documents SET payload=:d,updated_at=:t
            WHERE project_id=:p AND kind=:k AND doc_id=:i AND updated_at=:prev"""),
            dict(p=pid, k=KIND, i=DOC, d=data, t=stamp, prev=previous))
        if result.rowcount != 1:
            raise Conflict("用例目录已被其他人修改，请刷新后重试")
    else:
        db.execute(text("""INSERT INTO project_documents(project_id,kind,doc_id,payload,updated_at)
            VALUES(:p,:k,:i,:d,:t)"""), dict(p=pid, k=KIND, i=DOC, d=data, t=stamp))
    return stamp


def path_of(nodes, node_id):
    by_id = {n["id"]: n for n in nodes}
    chain, seen, cur = [], set(), by_id.get(node_id or "")
    while cur and cur["id"] not in seen and len(chain) < MAX_DEPTH:
        seen.add(cur["id"])
        chain.append(cur)
        cur = by_id.get(cur.get("parentId") or "")
    chain.reverse()
    return chain


def nodes_for_workspace(ws):
    """按项目工作空间反查目录树节点（供 service 层校验 nodeId）。"""
    path = Path(ws).resolve()
    with SessionLocal() as db:
        pid = versions.project_at(db, path)
        if not pid:
            return []
        return read_nodes(db, pid)[0]


@router.get("")
def listing(projectId: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    current(db, user, projectId)
    nodes, revision = read_nodes(db, projectId)
    return ok({"nodes": nodes, "revision": revision})


@router.post("")
def create(projectId: str, body: NodeIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    authorize(db, user, projectId, write=True)
    nodes, revision = read_nodes(db, projectId)
    parent = next((n for n in nodes if n["id"] == body.parentId), None) if body.parentId else None
    if body.parentId and not parent:
        raise NotFound("上级目录不存在，请刷新后重试")
    depth = len(path_of(nodes, parent["id"])) if parent else 0
    if depth >= MAX_DEPTH:
        raise BizException("用例目录最多三级（菜单 / 模块 / 功能）")
    siblings = [n for n in nodes if (n.get("parentId") or "") == (body.parentId or "")]
    if any(n["name"] == body.name for n in siblings):
        raise BizException("同级目录下已有同名目录")
    node = {"id": uuid.uuid4().hex[:12], "parentId": body.parentId or "", "name": body.name}
    nodes.append(node)
    revision = write_nodes(db, projectId, nodes, revision)
    db.commit()
    return ok({"nodes": nodes, "revision": revision, "node": node})


@router.put("/{node_id}")
def rename(node_id: str, projectId: str, body: NodeRename, db: Session = Depends(get_db),
           user=Depends(get_current_user)):
    authorize(db, user, projectId, write=True)
    nodes, revision = read_nodes(db, projectId)
    node = next((n for n in nodes if n["id"] == node_id), None)
    if not node:
        raise NotFound("目录不存在，请刷新后重试")
    if any(n is not node and (n.get("parentId") or "") == (node.get("parentId") or "") and n["name"] == body.name
           for n in nodes):
        raise BizException("同级目录下已有同名目录")
    node["name"] = body.name
    revision = write_nodes(db, projectId, nodes, revision)
    db.commit()
    return ok({"nodes": nodes, "revision": revision})


@router.delete("/{node_id}")
def remove(node_id: str, projectId: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    authorize(db, user, projectId, write=True)
    nodes, revision = read_nodes(db, projectId)
    node = next((n for n in nodes if n["id"] == node_id), None)
    if not node:
        raise NotFound("目录不存在，请刷新后重试")
    if any((n.get("parentId") or "") == node_id for n in nodes):
        raise BizException("该目录下还有子目录，请先删除子目录")
    from . import service as case_service
    ws = _resolve_workspace(db, projectId)
    root = Path(ws).resolve() / case_service.MANUAL
    used = [r for r in case_service._manual(root) if r.get("nodeId") == node_id]
    if used:
        raise BizException(f"该目录下还有 {len(used)} 条用例，请先调整这些用例的目录归属")
    nodes = [n for n in nodes if n["id"] != node_id]
    revision = write_nodes(db, projectId, nodes, revision)
    db.commit()
    return ok({"nodes": nodes, "revision": revision})
