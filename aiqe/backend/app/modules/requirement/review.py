"""需求导入与 AI 评审：直接作用于需求列表中的需求，评审结果随需求写回。"""
import asyncio
import base64
import json
import logging
import re
import time
import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, UploadFile, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.core.exceptions import BizException, Conflict, NotFound
from app.db.session import get_db
from app.modules.environment.router import _resolve_workspace
from app.modules.model_center.service import resolve_for_chat
from app.modules.project.access import authorize
from . import review_ai, review_files, service, tree
from .schemas import Requirement

router = APIRouter(prefix="/requirement-reviews/{project_id}", tags=["requirement_review"],
                   dependencies=[Depends(get_current_user)])
FILE = "req_file"


class Action(BaseModel):
    model_config = {"extra": "forbid"}
    version: str = Field(pattern=r"^[0-9a-f]{32}$")
    modelId: str = Field(default="", max_length=128)


def _requirement(ws, req_id):
    if not re.fullmatch(r"REQ-[0-9A-F]{12}", req_id):
        raise NotFound("未找到这条需求")
    return service._read(service._folder(ws) / f"{req_id}.yaml").model_dump()


def _write_file(db, pid, ref, mime, raw):
    payload = json.dumps(dict(ref, mime=mime, data=base64.b64encode(raw).decode("ascii")), ensure_ascii=False)
    db.execute(text("""INSERT INTO project_documents(project_id,kind,doc_id,payload,updated_at)
        VALUES(:p,:k,:i,:d,:t)"""),
        dict(p=pid, k=FILE, i=ref["id"], d=payload, t=int(time.time() * 1000)))


def _read_file(db, pid, key):
    row = db.execute(text("SELECT payload FROM project_documents WHERE project_id=:p AND kind=:k AND doc_id=:i"),
                     dict(p=pid, k=FILE, i=key)).first()
    if not row:
        raise NotFound("附件不存在")
    return json.loads(row.payload)


def store_files(db, pid, prototypes=()):
    result = {}
    for name, (mime, raw) in review_files.attachments(prototypes, prototype=True).items():
        ref = {"id": uuid.uuid4().hex, "name": name, "prototype": True}
        _write_file(db, pid, ref, mime, raw)
        result[name] = ref
    return result


def prototype_images(db, pid, files, prefix=""):
    images, total = [], 0
    for ref in files:
        if not ref.get("prototype"):
            continue
        image = _read_file(db, pid, ref["id"])
        raw = base64.b64decode(image["data"])
        total += len(raw)
        if total > 6 * review_files.MB:
            raise BizException(prefix + "每条需求的原型图合计不能超过 6 MB，请压缩后上传")
        try:
            review_files.verify_prototype(raw, image["mime"])
        except BizException as exc:
            raise BizException(prefix + image["name"] + "：" + exc.message) from exc
        images.append(image)
    return images


@router.get("/template")
def download_template(project_id: str):
    return Response(review_files.template(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": "attachment; filename=requirements.xlsx"})


@router.get("/files/{key}")
def download_file(project_id: str, key: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _resolve_workspace(db, project_id)
    item = _read_file(db, project_id, key)
    return Response(base64.b64decode(item["data"]), media_type=item["mime"], headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(item["name"]),
        "X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


@router.post("/import")
def import_sheet(project_id: str, sheet: UploadFile, prototypes: list[UploadFile] = File(default=[]),
                 nodeId: str = Form(""), db: Session = Depends(get_db), user=Depends(get_current_user)):
    """从 Excel 导入需求到需求列表（可按需求目录归类、同时上传原型图）。"""
    authorize(db, user, project_id, write=True)
    ws = _resolve_workspace(db, project_id)
    rows = review_files.spreadsheet(sheet)
    refs = store_files(db, project_id, prototypes)
    used, prepared = set(), []
    for number, fields, names in rows:
        for name in names:
            if name not in refs:
                raise BizException(f"第 {number} 行缺少需求文件 {name}，请在导入时一并选择")
        used.update(names)
        prepared.append((number, Requirement(title=fields["title"], description=fields["description"],
                                             acceptance=fields.get("acceptance", ""), priority=fields["priority"],
                                             files=[refs[name] for name in names], nodeId=nodeId.strip())))
    if set(refs) - used:
        raise BizException("表格没有引用这些文件：" + "、".join(sorted(set(refs) - used)))
    for _, body in prepared:
        tree.bind(db, project_id, body)
    created = []
    for number, body in prepared:
        try:
            created.append(service.save(ws, body))
        except BizException as exc:
            raise BizException(f"第 {number} 行：{exc.message}") from exc
    db.commit()
    return ok(created)


@router.post("/{req_id}/review")
async def review(project_id: str, req_id: str, body: Action, stream: bool = False,
                 db: Session = Depends(get_db), user=Depends(get_current_user)):
    authorize(db, user, project_id, write=True)
    ws = _resolve_workspace(db, project_id)
    item = _requirement(ws, req_id)
    if item["version"] != body.version:
        raise Conflict("需求已更新，请刷新后重新评审")
    config = resolve_for_chat(db, body.modelId)
    images = prototype_images(db, project_id, item.get("files", []))
    db.commit()  # 模型响应期间释放数据库连接
    if stream:
        return StreamingResponse(
            stream_results(db, user, project_id, req_id, body, config, item, images),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
        )
    result = await review_ai.generate(config, item, images)
    return finish(db, user, project_id, req_id, body, config, images, result)


def event(kind, **values):
    return "data: " + json.dumps({"type": kind, **values}, ensure_ascii=False) + "\n\n"


async def stream_results(db, user, pid, req_id, body, config, item, images):
    """模型完整返回后才写回需求；流中断则不保存。"""
    yield event("status", message="正在连接模型")
    queue = asyncio.Queue()
    task = asyncio.create_task(review_ai.generate(config, item, images, queue.put_nowait))
    task.add_done_callback(lambda _: queue.put_nowait(None))
    try:
        yield event("status", message="正在准备评审材料")
        while True:
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=8)
            except TimeoutError:
                yield ": keepalive\n\n"
                continue
            if msg is None:
                break
            if msg["type"] == "status":
                yield event("status", message=msg["message"])
            else:
                yield event("preview", data=msg["data"])
        result = await task
        yield event("status", message="正在保存评审结果")
        saved = finish(db, user, pid, req_id, body, config, images, result)
        yield event("done", data=saved["data"])
    except BizException as exc:
        yield event("error", message=exc.message)
    except Exception as exc:
        ref = uuid.uuid4().hex[:8]
        logging.getLogger(__name__).error("review stream ref=%s type=%s", ref, type(exc).__name__)
        yield event("error", message=f"评审处理失败，请刷新查看状态（诊断编号 {ref}）")
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)


def finish(db, user, project_id, req_id, body, config, images, result):
    authorize(db, user, project_id, write=True)
    ws = _resolve_workspace(db, project_id)
    review = {"result": result, "images": len(images), "at": int(time.time() * 1000),
              "by": user["username"], "model": (config or {}).get("model_code") or "默认模型"}
    saved = service.save_review(ws, req_id, review, body.version)
    return ok(saved)
