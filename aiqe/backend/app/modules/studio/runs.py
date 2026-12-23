"""Persistent project queue and reproducible execution snapshots."""
import json
import threading
import uuid
from typing import Literal

from pydantic import Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from app.db.session import SessionLocal
from app.core.exceptions import BizException, Conflict, NotFound
from app.modules.database_query import service as database
from app.modules.database_query.schemas import QuerySpec
from app.modules.project.access import current, authorize
from app.modules.project.documents import documents
from . import assets as a
from .engine import execute


class Launch(a.Strict):
    debugUntil: int = Field(0, ge=0, le=100)
    scenario: str = ""
    point: str = ""
    cases: list[str] = Field(default_factory=list, max_length=100)
    environment: str
    runner: str = "local"
    release: str = ""
    build: str = Field("", max_length=100)
    requestKey: str = Field("", max_length=100)
    parent: str = ""


class Mark(a.Strict):
    caseId: str
    state: Literal["passed", "failed", "blocked"]
    notes: str = Field("", max_length=2000)
    evidence: str = Field("", max_length=500)
    revision: int


def view(row, details=False):
    if not row:
        raise NotFound("执行记录不存在")
    item = {
        **json.loads(row.summary),
        "id": row.id,
        "runner": row.runner,
        "state": row.state,
        "created": row.created_at,
        "updated": row.updated_at,
    }
    if details:
        item.update(snapshot=json.loads(row.snapshot), result=json.loads(row.result))
    return item


def read(db, pid, rid, lock=False):
    return view(
        db.execute(
            text("SELECT * FROM studio_runs WHERE project_id=:p AND id=:i" + (" FOR UPDATE" if lock else "")),
            dict(p=pid, i=rid),
        ).first(),
        True,
    )


def history(db, pid, limit=100):
    return [
        view(row)
        for row in db.execute(
            text(
                """SELECT id,runner,state,created_at,updated_at,summary
        FROM studio_runs WHERE project_id=:p ORDER BY created_at DESC LIMIT :n"""
            ),
            dict(p=pid, n=limit),
        )
    ]


def enqueue(db, pid, user, ws, body):
    key = body.requestKey or None
    if key:
        found = db.scalar(
            text("SELECT id FROM studio_runs WHERE project_id=:p AND request_key=:k"), dict(p=pid, k=key)
        )
        if found:
            return found, False
    if body.parent:
        old = read(db, pid, body.parent)
        if old["state"] in ("queued", "running", "manual"):
            raise Conflict("请先结束本轮执行")
        snap = old["snapshot"]
        title, scenario, rev = old["title"], old["scenario"], old["revision"]
        runner, env, release, build = (old[k] for k in ("runner", "environment", "release", "build"))
        label = old["label"]
        if snap.get("base") and a.target_base(db,pid,ws,env)!=snap["base"]:
            raise Conflict("站点已变更，请从场景重新发起")
    else:
        runner, env, release, build = body.runner, body.environment, body.release, body.build
        tag = a.get(db, pid, "release", release) if release else {}
        label = tag.get("name", "")
        build = build or tag.get("build", "")
        if bool(body.cases) == bool(body.scenario):
            raise BizException("请选择手工用例或一个自动化场景")
        if body.cases:
            snap = {"cases": a.manual(ws, list(dict.fromkeys(body.cases)))}
            if body.point:
                point = a.get(db, pid, "point", body.point)
                a.check_point(ws, point)
                if set(body.cases) != set(point["cases"]):
                    raise BizException("验收项手工验证需覆盖全部关联用例，请从执行与复测单独运行部分用例")
                snap["point"] = point
            title, scenario, rev, runner = "手工验证 · " + snap["cases"][0]["title"], "", 0, "manual"
        else:
            src, snap = a.plan(db, pid, ws, body.scenario, env, runner)
            if body.debugUntil:
                if body.debugUntil > len(src["steps"]):
                    raise BizException("调试步骤超出范围")
                snap["steps"] = a.expand_steps(db, pid, src["steps"][:body.debugUntil])
                snap["rows"], snap["browsers"], snap["retries"] = snap["rows"][:1], snap["browsers"][:1], 0
                snap["debugUntil"] = body.debugUntil
            title, scenario, rev = src["name"], src["id"], src["revision"]
    a.valid_environment(ws, env)
    a.allow_execution(db, pid, user, env)
    manual = "cases" in snap
    if not manual and snap.get("failureCapture"):
        prefs = (documents(db, pid, "settings") or [{}])[0]
        snap["failureCapture"] = bool(prefs.get("failureCapture"))
    if not manual:
        if runner != "local" and not a.get(db, pid, "node", runner)["enabled"]:
            raise BizException("节点已停用")
        a.bindings(ws, env, snap)
    if len(a.dump(snap).encode()) > 5000000:
        raise BizException("请拆分本轮执行")
    info = dict(
        web=old.get("web",False) if body.parent else (not manual and src.get("source","").startswith("web:")),
        debugUntil=snap.get("debugUntil",0),
        title=title,
        scenario=scenario,
        revision=rev,
        environment=env,
        release=release,
        label=label,
        build=build,
        actor=user["username"],
        parent=body.parent,
        point=(snap.get("point") or {}).get("id", ""),
        pointRevision=(snap.get("point") or {}).get("revision", 0),
        total=len(snap["cases"]) if manual else len(snap["browsers"]) * len(snap["rows"]),
        passed=0,
        failed=0,
    )
    rid = uuid.uuid4().hex
    try:
        db.execute(
            text(
                """INSERT INTO studio_runs(id,project_id,runner,state,created_at,updated_at,summary,snapshot,result,request_key)
                          VALUES(:i,:p,:r,:s,:t,:t,:h,:d,:v,:k)"""
            ),
            dict(
                i=rid,
                p=pid,
                r=runner,
                s="manual" if manual else "queued",
                t=a.now(),
                h=a.dump(info),
                d=a.dump(snap),
                v="{}" if manual else "[]",
                k=key,
            ),
        )
    except IntegrityError:
        db.rollback()
        if key:
            found = db.scalar(
                text("SELECT id FROM studio_runs WHERE project_id=:p AND request_key=:k"), dict(p=pid, k=key)
            )
            if found:
                return found, False
        raise
    a.event(db, pid, user, "发起执行", title + " · " + env + " · " + rid)
    return rid, runner == "local"


def update(db, pid, item, state, result, **counts):
    summary = {
        k: v
        for k, v in item.items()
        if k not in {"id", "runner", "state", "created", "updated", "snapshot", "result"}
    }
    db.execute(
        text(
            """UPDATE studio_runs SET summary=:s,state=:state,updated_at=:t,result=:v,lease=''
                       WHERE id=:i AND project_id=:p"""
        ),
        dict(
            i=item["id"],
            p=pid,
            s=a.dump({**summary, **counts}),
            t=max(a.now(), item["updated"] + 1),
            state=state,
            v=a.dump(result),
        ),
    )


def mark(db, pid, rid, user, body):
    item = read(db, pid, rid, True)
    a.allow_execution(db, pid, user, item["environment"])
    if item["state"] != "manual" or item["updated"] != body.revision:
        raise Conflict("本轮已经结束或结果已更新，请刷新")
    if not any(c["id"] == body.caseId for c in item["snapshot"]["cases"]):
        raise BizException("用例不在本轮范围中")
    results = item["result"]
    results[body.caseId] = dict(body.model_dump(), actor=user["username"], time=a.now())
    passed = sum(v["state"] == "passed" for v in results.values())
    failed = len(results) - passed
    state = ("failed" if failed else "passed") if len(results) == item["total"] else "manual"
    update(db, pid, item, state, results, passed=passed, failed=failed)
    a.event(db, pid, user, "手工判定", body.caseId + " · " + body.state)
    db.commit()
    return read(db, pid, rid)


def claim(db, pid, runner, ws, rid=None):
    args = dict(p=pid, r=runner, i=rid)
    row = db.execute(
        text(
            """SELECT * FROM studio_runs WHERE project_id=:p AND runner=:r AND state='queued'
                           AND (:i IS NULL OR id=:i) ORDER BY created_at LIMIT 1 FOR UPDATE"""
        ),
        args,
    ).first()
    if not row:
        return None
    item = view(row, True)
    snap = item["snapshot"]
    try:
        if d := snap.get("androidDevice"):
            current = a.get(db,pid,"androidDevice",d["id"])
            if current["revision"] != d["revision"] or current["node"] != runner or not current["enabled"]:
                raise BizException("设备配置已变更，请重新执行")
        if snap.get("failureCapture") and not (documents(db, pid, "settings") or [{}])[0].get(
            "failureCapture"
        ):
            snap["failureCapture"] = False
        if snap["base"] and a.target_base(db,pid,ws,item["environment"])!=snap["base"]:
            raise BizException("站点已变更")
        values = a.bindings(ws, item["environment"], snap)
    except BizException as exc:
        update(db, pid, item, "failed", [], failed=item["total"], error=exc.message)
        db.commit()
        return None
    lease = uuid.uuid4().hex
    db.execute(
        text("UPDATE studio_runs SET state='running',lease=:l,updated_at=:t WHERE id=:i"),
        dict(l=lease, t=a.now(), i=row.id),
    )
    db.commit()
    return dict(id=row.id, lease=lease, plan=snap, variables=values, environment=item["environment"])


def active(db, pid, rid, lease, runner):
    result = db.execute(
        text(
            """UPDATE studio_runs SET updated_at=GREATEST(updated_at,:t) WHERE project_id=:p
                            AND id=:i AND state='running' AND lease=:l AND runner=:r
                            AND (runner='local' OR updated_at>=:t-120000)"""
        ),
        dict(p=pid, i=rid, l=lease, r=runner, t=a.now()),
    )
    db.commit()
    return bool(result.rowcount)


def finish(db, pid, rid, runner, lease, result, problem=""):
    item = read(db, pid, rid, True)
    if (
        item["state"] != "running"
        or runner != item["runner"]
        or not lease
        or db.scalar(text("SELECT lease FROM studio_runs WHERE id=:i"), dict(i=rid)) != lease
    ):
        raise Conflict("任务已取消或租约失效")
    if runner != "local" and a.now() - item["updated"] > 120000:
        raise Conflict("节点租约已超时，请重跑")
    plan = item["snapshot"]
    expected = {(b, i) for b in plan["browsers"] for i in range(1, len(plan["rows"]) + 1)}
    last = {}
    captured = False
    for row in result:
        pair = row["browser"], row["data"]
        if (
            pair not in expected
            or row["attempt"] != last.get(pair, {}).get("attempt", 0) + 1
            or row["attempt"] > plan["retries"] + 1
        ):
            raise BizException("无效数据行或重试次数")
        steps = row["steps"]
        if not steps or len(steps) > len(plan["steps"]):
            raise BizException("无效步骤结果")
        for i, s in enumerate(steps):
            spec = plan["steps"][i]
            if s.get("image"):
                if captured or s["ok"] or not plan.get("failureCapture") or not s["image"].startswith("/9j/"):
                    raise BizException("无法接收该截图")
                captured = True
            if s["ok"] and (
                s["action"] != spec["action"]
                or s["index"] != i + 1
                or (s["action"] == "http" and s.get("status") != spec["status"])
            ):
                raise BizException("步骤与快照不一致")
        row["passed"] = len(steps) == len(plan["steps"]) and all(s["ok"] for s in steps)
        last[pair] = row
    passed = sum(row["passed"] for row in last.values())
    failed = len(expected) - passed
    errors = [
        step.get("error") or step["action"]
        for row in last.values()
        for step in row["steps"]
        if not step["ok"]
    ]
    if not problem and len(last) != len(expected):
        problem = "执行结果不完整"
    update(
        db,
        pid,
        item,
        "failed" if failed or problem else "passed",
        result,
        passed=passed,
        failed=failed,
        error=problem or (errors[0] if errors else ""),
    )
    db.commit()


_slots = threading.BoundedSemaphore(3)


def local(pid, rid, user):
    with _slots, SessionLocal() as db:
        try:
            authorize(db, user, pid, write=True)
            ws = current(db, user, pid)["workspace_path"]
            job = claim(db, pid, "local", ws, rid)
        except BizException:
            return
        if not job:
            return

        def query(options):
            spec = QuerySpec.model_validate(options["spec"])
            with database.connection(ws, job["environment"], options["driver"]) as conn:
                res = database.query(conn, spec, options["driver"])
                a.event(db, pid, user, "场景数据库断言", job["environment"] + " · " + spec.table + " · " + rid)
                db.commit()
                return [dict(zip(res["columns"], row)) for row in res["rows"]]

        def alive():
            return active(db, pid, rid, job["lease"], "local")

        try:
            result = execute(job["plan"], job["variables"], query=query, alive=alive)
            finish(db, pid, rid, "local", job["lease"], result)
        except Conflict:
            db.rollback()
        except Exception as exc:
            db.rollback()
            if alive():
                finish(db, pid, rid, "local", job["lease"], [], type(exc).__name__)
