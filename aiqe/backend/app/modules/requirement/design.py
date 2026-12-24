"""AI 测试设计接口：基于正式需求生成测试用例建议（不写库），前端勾选后保存到用例管理。"""
import asyncio
import json
import logging
import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.common.response import ok
from app.core.deps import get_current_user
from app.core.exceptions import BizException, NotFound
from app.db.session import get_db
from app.modules.model_center.service import resolve_for_chat
from app.modules.project.access import authorize, current
from . import design_ai, service

router = APIRouter(prefix="/requirement-design", tags=["requirement_design"],
                   dependencies=[Depends(get_current_user)])


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")
    modelId: str = Field(default="", max_length=128)


def event(kind, **values):
    return "data: " + json.dumps({"type": kind, **values}, ensure_ascii=False) + "\n\n"


def _requirement(ws, req_id):
    item = next((row for row in service.list_items(ws)["items"] if row["id"] == req_id), None)
    if not item:
        raise NotFound("未找到这条需求")
    return item


@router.post("/{project_id}/{req_id}")
async def design(project_id: str, req_id: str, body: Action, stream: bool = False,
                 db: Session = Depends(get_db), user=Depends(get_current_user)):
    authorize(db, user, project_id)
    ws = current(db, user, project_id)["workspace_path"]
    item = _requirement(ws, req_id)
    config = resolve_for_chat(db, body.modelId)
    db.commit()
    if stream:
        return StreamingResponse(
            stream_design(config, item),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
        )
    return ok(await design_ai.generate(config, item))


async def stream_design(config, item):
    yield event("status", message="正在连接模型")
    queue = asyncio.Queue()
    task = asyncio.create_task(design_ai.generate(config, item, queue.put_nowait))
    task.add_done_callback(lambda _: queue.put_nowait(None))
    try:
        yield event("status", message="正在设计测试用例")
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
        yield event("done", data=result)
    except BizException as exc:
        yield event("error", message=exc.message)
    except Exception as exc:
        ref = uuid.uuid4().hex[:8]
        logging.getLogger(__name__).error("design stream ref=%s type=%s", ref, type(exc).__name__)
        yield event("error", message=f"AI 测试设计失败，请重试（诊断编号 {ref}）")
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
