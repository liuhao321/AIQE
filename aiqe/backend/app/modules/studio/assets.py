"""Typed project assets. MySQL owns revisions, JSON files are optional exports."""
import json
import re
import time
import uuid
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict, model_validator
from sqlalchemy import text

from app.core.exceptions import BizException, Conflict, NotFound
from app.modules.project.documents import documents
from app.modules.requirement import service as requirements
from app.modules.case_center import service as cases
from app.modules.database_query.schemas import QuerySpec, Driver
from app.modules.environment.service import list_environments
from app.modules.env_var.service import list_env_vars
from .engine import PRIVATE, VAR, origin, StepError

Kind = Literal[
    "point",
    "dataset",
    "element",
    "fragment",
    "scenario",
    "favorite",
    "node",
    "site",
    "schedule",
    "mock",
    "playbook",
]
Browser = Literal["chromium", "firefox", "webkit"]
KEY = r"^[a-zA-Z_][a-zA-Z_0-9]*$"
MANAGED = {"node", "site", "schedule", "playbook"}
UI = {"click", "fill", "text", "visible", "select", "check"}
APP = {"tap", "type", "appText"}


def now():
    return int(time.time() * 1000)


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def event(db, pid, user, action, detail):
    db.execute(
        text(
            """INSERT INTO studio_events(project_id,actor,action,detail,created_at)
                       VALUES(:p,:a,:k,:d,:t)"""
        ),
        dict(p=pid, a=user["username"], k=action, d=detail[:255], t=now()),
    )


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Step(Strict):
    action: Literal[
        "mock",
        "http",
        "query",
        "assert",
        "extract",
        "open",
        "click",
        "fill",
        "select",
        "check",
        "visible",
        "text",
        "tap",
        "type",
        "appText",
        "include",
    ]
    target: str = Field("", max_length=2048)
    value: object = ""
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"] = "GET"
    status: int = Field(200, ge=100, le=599)
    op: Literal["eq", "contains", "count", "exists"] = "eq"
    saveAs: str = Field("", max_length=64)

    @model_validator(mode="after")
    def validate_action(self):
        if self.action in UI | APP | {"http", "include", "query"} and not self.target.strip():
            raise ValueError("步骤缺少目标")
        if self.action == "extract" and not re.fullmatch(KEY, self.saveAs):
            raise ValueError("请填写提取变量名")
        if self.action == "http" and self.value and not isinstance(self.value, dict):
            raise ValueError("请求参数应为 JSON 对象")
        return self


class Asset(Strict):
    id: str = Field("", pattern=r"^([a-f0-9]{32})?$")
    revision: int = 0
    name: str = Field(min_length=1, max_length=100)
    notes: str = Field("", max_length=4000)
    requirement: str = ""
    version: str = ""
    cases: list[str] = Field(default_factory=list, max_length=100)
    caseRevisions: dict[str, str] = Field(default_factory=dict, max_length=100)
    point: str = ""
    source: str = ""
    pages: list[str] = Field(default_factory=list, max_length=20)
    dataset: str = ""
    rows: list[dict] = Field(default_factory=list, max_length=100)
    selector: str = Field("", max_length=500)
    steps: list[Step] = Field(default_factory=list, max_length=100)
    browsers: list[Browser] = Field(default_factory=list, max_length=3)
    driver: Driver = "mysql"
    spec: QuerySpec | None = None
    environment: str = Field("", max_length=64)
    base: str = Field("", max_length=500)
    runner: str = "local"
    scenario: str = ""
    release: str = ""
    interval: int = Field(60, ge=5, le=43200)
    enabled: bool = True
    nextRun: int = 0
    device: str = Field("", max_length=200)
    response: object = None
    keywords: list[str] = Field(default_factory=list, max_length=20)
    promptIds: list[str] = Field(default_factory=list, max_length=5)
    folders: list[str] = Field(default_factory=list, max_length=5)
    agent: str = ""
    managersOnly: bool = False


def get(db, pid, kind, key, lock=False):
    row = db.execute(
        text(
            "SELECT payload,updated_at FROM project_documents WHERE project_id=:p AND kind=:k AND doc_id=:i"
            + (" FOR UPDATE" if lock else "")
        ),
        dict(p=pid, k=kind, i=key),
    ).first()
    if not row:
        raise NotFound("关联的记录不存在，请刷新后重试")
    return dict(json.loads(row.payload), revision=row.updated_at)


def put(db, pid, kind, data):
    d = {**data}
    rev = d.pop("revision", 0)
    key = d["id"] = d.get("id") or uuid.uuid4().hex
    ts = max(now(), rev + 1)
    params = dict(p=pid, k=kind, i=key, t=ts, d=dump(d), r=rev)
    if rev:
        stmt = """UPDATE project_documents SET updated_at=:t,payload=:d
                WHERE project_id=:p AND kind=:k AND doc_id=:i AND updated_at=:r"""
    else:
        stmt = """INSERT INTO project_documents(project_id,kind,doc_id,payload,updated_at) VALUES(:p,:k,:i,:d,:t)"""
    if not db.execute(text(stmt), params).rowcount:
        raise Conflict("内容已更新，请刷新重试")
    return dict(d, revision=ts)


def match_playbook(db, pid, message):
    if not pid:
        return None
    text = message.casefold()[:2000]
    hits = [
        (len(word), rule["revision"], rule)
        for rule in documents(db, pid, "playbook")
        if rule["enabled"]
        for word in rule["keywords"]
        if word.casefold() in text
    ]
    return max(hits, key=lambda x: x[:2])[2] if hits else None


def allow_execution(db, pid, user, environment):
    from app.modules.project.access import authorize

    if any(
        s["environment"].casefold() == environment.casefold() and s.get("managersOnly")
        for s in documents(db, pid, "site")
    ):
        authorize(db, user, pid, manage=True)


def valid_environment(ws, environment):
    if not any(e["key"] == environment and e["enabled"] for e in list_environments(ws)):
        raise BizException("请先选择启用的项目环境")


def requirement(ws, key):
    result = next((r for r in requirements.list_items(ws)["items"] if r["id"] == key), None)
    if not result or result["status"] == "archived":
        raise BizException("需求不存在或已归档")
    return result


def manual(ws, keys):
    index = {c["id"]: c for c in cases.library(ws, "manual")["items"]}
    if set(keys) - index.keys():
        raise BizException("手工用例不存在")
    return [
        {
            k: index[i][k]
            for k in (
                "id",
                "revision",
                "title",
                "priority",
                "requirement",
                "steps",
                "precondition",
                "expected",
            )
        }
        for i in keys
    ]


def validate(db, pid, ws, kind, asset):
    d = asset.model_dump()
    if bool(asset.id) != bool(asset.revision):
        raise Conflict("编号和版本必须同时提供")
    if not asset.name.strip() or len(dump(d).encode()) > 400000:
        raise BizException("请填写名称并将单项内容控制在 400 KB 内")
    if re.search(
        r'"[^"]*(?:password|secret|token|authorization|cookie|api.?key|密码|密钥)[^"]*"\s*:', dump(d), re.I
    ):
        raise BizException("请移除敏感字段，测试资产仅支持非敏感数据")
    if kind == "playbook":
        from app.modules.knowledge_context.service import resolve_folders
        from app.modules.agent_runtime.service import resolve_agent
        from app.modules.prompt_center.service import load_prompts

        d["keywords"] = list(dict.fromkeys(x.strip() for x in asset.keywords if x.strip()))
        if not d["keywords"] or not (asset.agent or asset.promptIds or asset.folders):
            raise BizException("请填写关键词，并至少关联智能体、提示词或知识库中的一项")
        if asset.agent and not resolve_agent(db, asset.agent, pid)["enabled"]:
            raise BizException("智能体已停用")
        if len(resolve_folders(ws, asset.folders)) != len(asset.folders):
            raise BizException("知识库目录不可用")
        if asset.promptIds and load_prompts(db, asset.promptIds)[1]:
            raise BizException("关联的提示词不存在")
    if kind == "point":
        req = requirement(ws, asset.requirement)
        if req["version"] != asset.version:
            raise Conflict("需求已更新，请复核验收项后重新关联")
        linked = manual(ws, asset.cases)
        d["caseRevisions"] = {c["id"]: c["revision"] for c in linked}
        if any(c["requirement"] != asset.requirement for c in linked):
            raise BizException("请关联本需求下的用例")
    if kind == "dataset" and (
        not asset.rows or any(not r or any(not re.fullmatch(KEY, k) for k in r) for r in asset.rows)
    ):
        raise BizException("数据集需要非空对象数组，字段名请使用英文、数字和下划线")
    if kind == "element" and not asset.selector.strip():
        raise BizException("请填写定位器")
    if kind == "favorite" and not asset.spec:
        raise BizException("请从数据库管理保存查询")
    if kind in ("scenario", "fragment"):
        if asset.cases:
            d["caseRevisions"] = {case["id"]:case["revision"] for case in manual(ws, asset.cases)}
        if not asset.steps or (kind == "fragment" and any(s.action == "include" for s in asset.steps)):
            raise BizException("请添加步骤，公共步骤不允许嵌套")
        if asset.dataset:
            get(db, pid, "dataset", asset.dataset)
        if asset.point:
            get(db, pid, "point", asset.point)
        check_web_steps(d, expand_steps(db, pid, d["steps"]))
    if kind in ("schedule", "site"):
        valid_environment(ws, asset.environment)
    if kind == "site":
        try:
            origin(asset.base)
        except StepError as exc:
            raise BizException(str(exc))
        if "?" in asset.base or "#" in asset.base or "\\" in asset.base:
            raise BizException("站点地址不能包含参数或片段")
        if any(
            s["environment"] == asset.environment and s["id"] != asset.id for s in documents(db, pid, "site")
        ):
            raise Conflict("当前环境已有站点，请直接编辑")
    if kind == "schedule":
        get(db, pid, "scenario", asset.scenario)
        if asset.runner != "local":
            get(db, pid, "node", asset.runner)
        if asset.release:
            get(db, pid, "release", asset.release)
        d["nextRun"] = now() + asset.interval * 60000
    return d


def check_web_steps(asset, steps):
    if asset.get("source", "").startswith("web:") and any(s["action"] not in UI | {"open"} for s in steps):
        raise BizException("WEB 用例及其公共操作只能包含浏览器步骤")


def expand_steps(db, pid, steps):
    expanded = []
    for s in steps:
        expanded.extend(get(db, pid, "fragment", s["target"])["steps"] if s["action"] == "include" else [s])
    if len(expanded) > 150:
        raise BizException("展开后最多支持 150 步")
    result = []
    for s in expanded:
        a, t = s["action"], s["target"]
        if a in UI | APP and t.startswith("@"):
            s = dict(s, target=get(db, pid, "element", t[1:])["selector"])
        elif a == "query":
            q = get(db, pid, "favorite", t)
            s = dict(s, value={"spec": q["spec"], "driver": q["driver"]})
        elif a == "mock" and t.startswith("@"):
            s = dict(s, value=get(db, pid, "mock", t[1:])["response"])
        result.append(s)
    return result


def target_base(db,pid,ws,env):
    # 沿用已绑定的站点规则。无旧配置的项目直接使用所选环境的 TEST_URL。
    site=next((s for s in documents(db,pid,"site") if s["environment"]==env),None)
    if site:
        if not site["enabled"]:
            raise BizException("项目站点已停用")
        return site["base"]
    base=next((v["value"].strip() for v in list_env_vars(ws,env) if v["key"]=="TEST_URL"),"")
    try:
        origin(base)
    except StepError:
        raise BizException("请在当前项目的环境与变量中填写有效的 TEST_URL")
    if "?" in base or "#" in base or "\\" in base:
        raise BizException("TEST_URL 请使用不含查询参数和片段的站点地址")
    return base


def plan(db, pid, ws, scenario, env, runner):
    scenario = get(db, pid, "scenario", scenario)
    if scenario.get("caseRevisions") and any(
        case["revision"] != scenario["caseRevisions"].get(case["id"])
        for case in manual(ws, scenario["cases"])
    ):
        raise Conflict("业务用例已更新，请复核 WEB 步骤并重新保存")
    steps = expand_steps(db, pid, scenario["steps"])
    check_web_steps(scenario, steps)
    actions = {s["action"] for s in steps}
    if actions & APP and runner == "local":
        raise BizException("APP 步骤请选择已配置 Appium 的桌面节点")
    device=next((x for x in documents(db,pid,"androidDevice") if x["node"]==runner),None) if actions & APP else None
    if device and not device["enabled"]:
        raise BizException("节点关联设备已停用")
    if "query" in actions and runner != "local":
        raise BizException("数据库断言只能在平台节点运行")
    if not actions & {"http", "assert", "visible", "text", "appText"}:
        raise BizException("至少添加一条可判定的断言")
    if actions & UI and "open" not in actions:
        raise BizException("WEB 步骤需要打开页面")
    base = ""
    if actions & {"http", "open"}:
        valid_environment(ws,env)
        base = target_base(db,pid,ws,env)
    point = get(db, pid, "point", scenario["point"]) if scenario["point"] else None
    if point:
        check_point(ws, point)
    settings = (documents(db, pid, "settings") or [{}])[0]
    rows = get(db, pid, "dataset", scenario["dataset"])["rows"] if scenario["dataset"] else [{}]
    browsers = list(dict.fromkeys(scenario["browsers"])) or [settings.get("browser", "chromium")]
    if "open" not in actions:
        browsers = ["-"]
    if len(rows) * len(browsers) * len(steps) * (1 + settings.get("retries", 0)) > 1200:
        raise BizException("单轮含重试最多执行 1200 步，请拆分数据集")
    out = dict(
        steps=steps,
        rows=rows,
        browsers=browsers,
        base=base,
        point=point,
        timeout=settings.get("timeout", 30),
        retries=settings.get("retries", 0),
        headless=settings.get("headless", True),
        failureCapture=settings.get("failureCapture", False),
    )
    if device:
        out["androidDevice"]={k:device[k] for k in ("id","serial","package","revision")}
    if len(dump(out).encode()) > 1500000:
        raise BizException("快照过大，请拆分场景")
    return scenario, out


def check_point(ws, point):
    if requirement(ws, point["requirement"])["version"] != point["version"]:
        raise Conflict("需求发生变更，请复核关联验收项")
    if any(c["revision"] != point.get("caseRevisions", {}).get(c["id"]) for c in manual(ws, point["cases"])):
        raise Conflict("关联的手工用例已变更，请复核验收项")


def bindings(ws, env, plan):
    valid_environment(ws, env)
    known = set.intersection(*(set(row) for row in plan["rows"]))
    keys = set()
    for step in plan["steps"]:
        keys.update(set(VAR.findall(dump(step))) - known)
        if step["action"] == "extract":
            known.add(step["saveAs"])
    values = {
        e["key"]: e["value"]
        for e in list_env_vars(ws, env)
        if e["key"] in keys and not PRIVATE.search(e["key"])
    }
    if keys - values.keys():
        raise BizException("缺少普通变量或引用了受限字段 · " + ", ".join(sorted(keys - values.keys()))[:160])
    return values


def export(ws, kind, item):
    root = Path(ws).resolve()
    folder = root / "AI-执行资产" / kind
    if not folder.resolve().is_relative_to(root):
        raise BizException("导出目录不可用")
    folder.mkdir(exist_ok=True, parents=True)
    name = item["id"] + "-" + str(item["revision"]) + ".json"
    if not re.fullmatch(r"[a-f0-9]{32}-\d+\.json", name):
        raise BizException("无效资产编号")
    try:
        with (folder / name).open("x", encoding="utf8") as f:
            json.dump(item, f, ensure_ascii=False, indent=2)
    except FileExistsError:
        raise Conflict("此版本已导出，请在工作空间查看")
    return (folder / name).relative_to(root).as_posix()
