import json
from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import Field
from sqlalchemy import text
from app.common.response import ok
from app.core.deps import get_current_user
from app.core.exceptions import BizException, Conflict, Forbidden
from app.db.session import get_db
from app.modules.project.access import current, authorize
from app.modules.project.documents import documents
from . import assets as a, runs as r

router = APIRouter(prefix="/studio/{project_id}", tags=["studio"])


class Context:
    def __init__(self, project_id: str, user=Depends(get_current_user), db=Depends(get_db)):
        self.db, self.pid, self.user = db, project_id, user
        project = current(db, user, project_id)
        self.ws = project["workspace_path"]
        self.role = project["role"]
        if not self.ws:
            raise BizException("请配置工作空间")

    def manage(self):
        authorize(self.db, self.user, self.pid, manage=True)


@router.get("/resources")
def resources(c: Context = Depends()):
    from app.modules.agent_center.service import list_agents
    from app.modules.prompt_center.service import list_prompts
    from app.modules.knowledge.service import build_dir_tree, KB_ROOT
    from pathlib import Path

    def paths(nodes):
        for n in nodes:
            yield n["path"]
            yield from paths(n.get("children") or [])

    folders = list(paths(build_dir_tree(c.ws)["nodes"])) if (Path(c.ws) / KB_ROOT).is_dir() else []
    agents = [
        {k: s[k] for k in ("id", "name", "skills", "mcp", "prompts")}
        for s in list_agents(c.db, c.pid)
        if s["enabled"]
    ]
    return ok(
        dict(
            agents=agents,
            prompts=[dict(id=x["id"], name=x["name"]) for x in list_prompts(c.db)],
            folders=folders,
        )
    )


@router.get("/assets/{kind}")
def assets(kind: a.Kind, compact: bool = False, c: Context = Depends()):
    if kind == "favorite" and c.role == "只读":
        raise Forbidden("只读成员不能访问收藏查询")
    if compact and kind != "node":
        fields = ("name", "point", "selector")
        query = (
            "SELECT doc_id,updated_at,"
            + ",".join(f"JSON_UNQUOTE(JSON_EXTRACT(payload,'$.{field}'))" for field in fields)
            + " FROM project_documents WHERE project_id=:p AND kind=:k ORDER BY updated_at DESC"
        )
        return ok(
            [
                dict(id=row[0], revision=row[1], **dict(zip(fields, row[2:])))
                for row in c.db.execute(text(query), dict(p=c.pid, k=kind))
            ]
        )
    items = documents(c.db, c.pid, kind)
    if kind == "node":
        beats = {b["id"]: b["revision"] for b in documents(c.db, c.pid, "heartbeat")}
        bound = {d["node"]:d for d in documents(c.db,c.pid,"androidDevice") if d["node"]}
        for x in items:
            x["lastSeen"] = beats.get(x["id"], 0)
            if compact and x["id"] in bound:
                device=bound[x["id"]]
                x["name"]+=" · "+device["name"]+("" if device["enabled"] else "（设备已停用）")
    return ok(items)


@router.put("/assets/{kind}")
def save(kind: a.Kind, body: a.Asset, c: Context = Depends()):
    authorize(c.db, c.user, c.pid, write=True)
    if kind in a.MANAGED:
        c.manage()
    data = a.validate(c.db, c.pid, c.ws, kind, body)
    saved = a.put(c.db, c.pid, kind, data)
    a.event(c.db, c.pid, c.user, "修改" if body.id else "新增", kind + " · " + body.name)
    c.db.commit()
    return ok(saved)


@router.post("/assets/{kind}/{key}/export")
def export(kind: a.Kind, key: str, c: Context = Depends()):
    row = a.get(c.db, c.pid, kind, key)
    if kind == "favorite":
        raise Forbidden("请勿导出查询条件")
    path = a.export(c.ws, kind, row)
    a.event(c.db, c.pid, c.user, "导出", path)
    c.db.commit()
    return ok(path)


@router.delete("/assets/{kind}/{key}")
def delete(kind: a.Kind, key: str, revision: int, c: Context = Depends()):
    authorize(c.db, c.user, c.pid, write=True)
    if kind in a.MANAGED:
        c.manage()
    row = a.get(c.db, c.pid, kind, key, True)
    if row["revision"] != revision:
        raise Conflict("资产已修改，请刷新后再删除")
    if kind=="node" and any(x["node"]==key for x in documents(c.db,c.pid,"androidDevice")):
        raise Conflict("请先到设备管理解除节点绑定")
    for other in ("fragment", "scenario", "schedule"):
        for ref in documents(c.db, c.pid, other):
            if key in a.dump(ref) and key != ref["id"]:
                raise Conflict("请先解除引用 · " + ref["name"])
    if kind in {"site", "node"} and c.db.scalar(
        text(
            """SELECT COUNT(*) FROM studio_runs WHERE project_id=:p
        AND state IN ('queued','running') AND (runner=:k OR :site=1)"""
        ),
        dict(p=c.pid, k=key, site=int(kind == "site")),
    ):
        raise Conflict("请先结束相关任务")
    c.db.execute(
        text("DELETE FROM project_documents WHERE project_id=:p AND kind=:k AND doc_id=:i"),
        dict(p=c.pid, k=kind, i=key),
    )
    a.event(c.db, c.pid, c.user, "删除", kind + " · " + row["name"])
    c.db.commit()
    return ok(True)


@router.get("/overview")
def overview(c: Context = Depends()):
    reqs = a.requirements.list_items(c.ws)
    manual = a.cases.library(c.ws, "manual")
    compact = [
        {k: x[k] for k in ("id", "title", "requirement", "priority", "revision")} for x in manual["items"]
    ]
    return ok(
        dict(
            requirements=[
                {k: x[k] for k in ("id", "title", "version", "acceptance", "status")} for x in reqs["items"]
            ],
            cases=compact,
            incomplete=bool(reqs["invalidFiles"] or manual["invalid"]),
        )
    )


@router.get("/events")
def events(c: Context = Depends()):
    c.manage()
    return ok(
        [
            dict(x)
            for x in c.db.execute(
                text(
                    """SELECT actor,action,detail,created_at FROM studio_events
                    WHERE project_id=:p ORDER BY id DESC LIMIT 200"""
                ),
                dict(p=c.pid),
            ).mappings()
        ]
    )


@router.get("/summary")
def summary(c: Context = Depends()):
    rows = r.history(c.db, c.pid)
    counts = dict(
        c.db.execute(
            text(
                """SELECT kind,COUNT(*) FROM project_documents WHERE project_id=:p
            AND kind IN ('point','scenario') GROUP BY kind"""
            ),
            dict(p=c.pid),
        ).all()
    )
    return ok(
        dict(
            points=counts.get("point", 0),
            scenarios=counts.get("scenario", 0),
            total=len(rows),
            passed=sum(x["state"] == "passed" for x in rows),
            failed=sum(x["state"] == "failed" for x in rows),
            last=rows[0] if rows else None,
        )
    )


@router.get("/runs")
def recent(c: Context = Depends()):
    return ok(r.history(c.db, c.pid))


@router.get("/runs/{rid}")
def run(rid: str, c: Context = Depends()):
    item = r.read(c.db, c.pid, rid)
    if c.role == "只读":
        if item["scenario"]:
            for group in item["result"]:
                for step in group["steps"]:
                    step.pop("image", None)
        for s in item["snapshot"].get("steps", []):
            if s["action"] == "query":
                s["value"] = None
    return ok(item)


@router.post("/runs/{rid}/archive")
def archive(rid: str, upload: bool = False, c: Context = Depends()):
    from .reports import archive

    return ok(archive(c, rid, upload))


@router.post("/runs")
def launch(body: r.Launch, background: BackgroundTasks, c: Context = Depends()):
    authorize(c.db, c.user, c.pid, write=True)
    rid, local = r.enqueue(c.db, c.pid, c.user, c.ws, body)
    c.db.commit()
    item = r.read(c.db, c.pid, rid)
    if local:
        background.add_task(r.local, c.pid, rid, c.user)
    return ok(item)


@router.post("/runs/{rid}/mark")
def mark(rid: str, body: r.Mark, c: Context = Depends()):
    return ok(r.mark(c.db, c.pid, rid, c.user, body))


@router.post("/runs/{rid}/cancel")
def cancel(rid: str, c: Context = Depends()):
    item = r.read(c.db, c.pid, rid, True)
    if item["actor"] != c.user["username"]:
        c.manage()
    if item["state"] not in {"manual", "queued", "running"}:
        raise Conflict("本轮已经结束")
    r.update(c.db, c.pid, item, "cancelled", item["result"])
    a.event(c.db, c.pid, c.user, "取消执行", rid)
    c.db.commit()
    return ok(True)


@router.post("/tick")
def tick(background: BackgroundTasks, c: Context = Depends()):
    c.manage()
    started = []
    for schedule in documents(c.db, c.pid, "schedule"):
        if not schedule["enabled"] or schedule["nextRun"] > a.now():
            continue
        s = a.get(c.db, c.pid, "schedule", schedule["id"], True)
        if not s["enabled"] or s["nextRun"] > a.now():
            c.db.commit()
            continue
        try:
            opts = {k: s[k] for k in ("scenario", "runner", "environment", "release")}
            body = r.Launch(**opts, build=s["name"], requestKey="schedule-" + s["id"] + "-" + str(s["nextRun"]))
            rid, local = r.enqueue(c.db, c.pid, c.user, c.ws, body)
            started.append(rid)
            if local:
                background.add_task(r.local, c.pid, rid, c.user)
        except BizException as exc:
            a.event(c.db, c.pid, c.user, "调度失败", s["name"] + " · " + exc.message)
        s["nextRun"] = a.now() + s["interval"] * 60000
        a.put(c.db, c.pid, "schedule", s)
        c.db.commit()
    return ok(started)


class Evidence(a.Strict):
    index: int
    action: str = Field(max_length=32)
    ok: bool
    elapsed: int = Field(0, ge=0)
    status: int | None = None
    error: str = Field("", max_length=160)
    image: str | None = Field(None, max_length=400000, pattern=r"^[A-Za-z0-9+/]+=*$")


class Attempt(a.Strict):
    browser: str
    data: int
    attempt: int
    passed: bool
    steps: list[Evidence] = Field(max_length=150)


class Receipt(a.Strict):
    id: str
    lease: str
    result: list[Attempt] = Field(default_factory=list, max_length=1200)
    problem: str = Field("", max_length=150)


@router.post("/workers/{node}/pull")
def pull(node: str, c: Context = Depends()):
    c.manage()
    if not a.get(c.db, c.pid, "node", node, True)["enabled"]:
        raise Forbidden("节点已停用")
    db = c.db
    db.execute(
        text(
            """INSERT INTO project_documents(project_id,kind,doc_id,payload,updated_at)
          VALUES(:p,'heartbeat',:n,:d,:t) ON DUPLICATE KEY UPDATE updated_at=:t"""
        ),
        dict(p=c.pid, n=node, d=json.dumps({"id": node}), t=a.now()),
    )
    running = db.execute(
        text(
            """SELECT * FROM studio_runs WHERE project_id=:p AND runner=:n AND state='running'
                               LIMIT 1 FOR UPDATE"""
        ),
        dict(p=c.pid, n=node),
    ).first()
    if running:
        if running.updated_at < a.now() - 120000:
            item = r.view(running, True)
            r.update(db, c.pid, item, "failed", [], failed=item["total"], error="节点心跳超时")
        db.commit()
        return ok(None)
    job = r.claim(db, c.pid, node, c.ws)
    db.commit()
    return ok(job)


@router.post("/workers/{node}/heartbeat")
def heartbeat(node: str, body: Receipt, c: Context = Depends()):
    c.manage()
    if not a.get(c.db, c.pid, "node", node)["enabled"]:
        return ok(False)
    return ok(bool(body.lease) and r.active(c.db, c.pid, body.id, body.lease, node))


@router.post("/workers/{node}/finish")
def finish(node: str, body: Receipt, c: Context = Depends()):
    c.manage()
    r.finish(
        c.db,
        c.pid,
        body.id,
        node,
        body.lease,
        [x.model_dump(exclude_none=True) for x in body.result],
        body.problem,
    )
    return ok(True)
