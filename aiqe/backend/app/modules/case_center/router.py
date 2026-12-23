from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.core.exceptions import BizException
from app.db.session import get_db
from app.modules.environment.router import _resolve_workspace
from app.modules.project.access import authorize
from . import imports, service, tree as case_tree
from .schemas import Kind, CaseIn, Channel, PlanIn, Proposal, Review

router = APIRouter(prefix="/case-center", tags=["case_center"], dependencies=[Depends(get_current_user)])


def workspace(projectId: str, db: Session = Depends(get_db)):
    return _resolve_workspace(db, projectId)


@router.get("/manual/template")
def manual_template():
    return Response(imports.template(),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": "attachment; filename=manual_cases.xlsx"})


@router.post("/manual/import")
def manual_import(sheet: UploadFile, projectId: str, nodeId: str = Form(""),
                  db: Session = Depends(get_db), user=Depends(get_current_user)):
    """从 Excel 导入手工用例：按「所属用例目录」列归类（不存在则自动创建），按行一一对应步骤与预期。"""
    authorize(db, user, projectId, write=True)
    ws = workspace(projectId, db)
    rows = imports.spreadsheet(sheet)
    nodes, revision = case_tree.read_nodes(db, projectId)
    prepared_nodes = list(nodes)
    reqs = service.requirements.list_items(ws)["items"]
    lookup = {}
    for row in reqs:
        lookup[row["id"]] = row["id"]
        lookup[row["title"]] = row["id"]
    prepared = []
    for number, fields in rows:
        try:
            node_id = imports.ensure_dir(prepared_nodes, fields["dir"]) if fields["dir"] else nodeId.strip()
            if node_id and not any(n["id"] == node_id for n in prepared_nodes):
                raise BizException("所选用例目录不存在，请刷新后重选")
            req_text = fields["requirement"]
            req_id = ""
            if req_text:
                req_id = lookup.get(req_text, "")
                if not req_id:
                    raise BizException("找不到关联需求：" + req_text)
            prepared.append((number, CaseIn(
                title=fields["title"], precondition=fields["precondition"], steps=fields["steps"],
                expected=fields["expected"], priority=fields["priority"], nodeId=node_id,
                requirement=req_id, module="" if node_id else "未分类", result="pending")))
        except BizException as exc:
            raise BizException(f"第 {number} 行：{exc.message}") from exc
    if len(prepared_nodes) != len(nodes):
        case_tree.write_nodes(db, projectId, prepared_nodes, revision)
        db.commit()  # 先落库新建的目录，用例保存时会按目录树校验并回填测试模块
    created = []
    for number, body in prepared:
        try:
            created.append(service.save(ws, "manual", body))
        except BizException as exc:
            raise BizException(f"第 {number} 行：{exc.message}") from exc
    db.commit()
    return ok(created)


@router.post("/manual/proposals")
def propose(body: Proposal, ws: str = Depends(workspace)):
    return ok(service.propose(ws, body))


@router.post("/manual/proposals/{draft_id}")
def review(draft_id: str, body: Review, ws: str = Depends(workspace), user=Depends(get_current_user)):
    return ok(service.review(ws, draft_id, body, str(user["id"])))


@router.get("/coverage/summary")
def coverage(ws: str = Depends(workspace)):
    return ok(service.coverage(ws))


@router.get("/{kind}")
def cases(kind: Kind, ws: str = Depends(workspace)):
    return ok(service.library(ws, kind))


@router.post("/{kind}")
def create(kind: Kind, body: CaseIn, ws: str = Depends(workspace)):
    return ok(service.save(ws, kind, body))


@router.put("/{kind}/{case_id}")
def update(kind: Kind, case_id: str, body: CaseIn, ws: str = Depends(workspace)):
    return ok(service.save(ws, kind, body, case_id))


@router.post("/{kind}/plan")
def generate_plan(kind: Channel, body: PlanIn, ws: str = Depends(workspace)):
    return ok(service.generate_plan(ws, kind, body))
