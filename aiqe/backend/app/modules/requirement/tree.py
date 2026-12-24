"""需求目录树：菜单 → 模块 → 功能（最多三级）。目录在需求列表维护，发布/编辑需求时按 nodeId 绑定。"""
import json
import time
import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.core.exceptions import BizException, Conflict, NotFound
from app.db.session import get_db
from app.modules.environment.router import _resolve_workspace
from app.modules.project.access import authorize, current
from . import service

router = APIRouter(prefix="/requirement-tree", tags=["requirement_tree"],
                   dependencies=[Depends(get_current_user)])
KIND = "req_tree"
DOC = "tree"
LEVELS = ("菜单", "模块", "功能")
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
            raise Conflict("需求目录已被其他人修改，请刷新后重试")
    else:
        db.execute(text("""INSERT INTO project_documents(project_id,kind,doc_id,payload,updated_at)
            VALUES(:p,:k,:i,:d,:t)"""), dict(p=pid, k=KIND, i=DOC, d=data, t=stamp))
    return stamp


def path_of(nodes, node_id):
    """从根到该节点的链路（最多三级）。节点不存在返回空列表。"""
    by_id = {n["id"]: n for n in nodes}
    chain, seen, cur = [], set(), by_id.get(node_id or "")
    while cur and cur["id"] not in seen and len(chain) < MAX_DEPTH:
        seen.add(cur["id"])
        chain.append(cur)
        cur = by_id.get(cur.get("parentId") or "")
    chain.reverse()
    return chain


def names_of(chain):
    names = [n["name"] for n in chain] + ["", "", ""]
    return names[0], names[1], names[2]


def bind(db, pid, body):
    """按 nodeId 反查菜单 / 模块 / 功能名称写回需求；未选目录则清空。"""
    if not body.nodeId:
        body.menu = body.module = body.feature = ""
        return body
    nodes, _ = read_nodes(db, pid)
    chain = path_of(nodes, body.nodeId)
    if not chain:
        raise BizException("所选需求目录不存在，请刷新后重选")
    body.menu, body.module, body.feature = names_of(chain)
    return body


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
        raise BizException("需求目录最多三级（菜单 / 模块 / 功能）")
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
    ws = _resolve_workspace(db, projectId)
    used = [i for i in service.list_items(ws)["items"] if i.get("nodeId") == node_id]
    if used:
        raise BizException(f"该目录下还有 {len(used)} 条需求，请先调整这些需求的目录归属")
    nodes = [n for n in nodes if n["id"] != node_id]
    revision = write_nodes(db, projectId, nodes, revision)
    db.commit()
    return ok({"nodes": nodes, "revision": revision})
