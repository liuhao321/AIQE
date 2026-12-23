"""Generate reviewable WEB drafts. No model output can launch a run or modify assets."""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy.exc import IntegrityError

from app.common.response import ok
from app.core.exceptions import BizException, Conflict
from app.modules.model_center.service import resolve_for_chat
from app.modules.project.access import authorize
from app.modules.record_center.snap import pair
from app.modules.requirement import design_ai
from app.modules.requirement.review_ai import clean
from app.modules.workspace.service import safe_join
from . import assets as a
from .router import Context

router = APIRouter(prefix="/studio/{project_id}/web", tags=["web-design"])


def candidates(data):
    found = {}
    for e in data.get("elements") or []:
        if not isinstance(e, dict) or not isinstance(e.get("selectors"), list):
            continue
        selectors = [s for s in e["selectors"] if isinstance(s, str) and 0 < len(s) <= 500]
        if selectors and isinstance(e.get("name"), str):
            found[selectors[0]] = dict(name=e["name"][:70], selector=selectors[0],
                                       alternatives=selectors[1:5], type=e.get("type"), disabled=bool(e.get("disabled")))
    if not found:
        # Older snapshots have semantic labels only. Never infer input CSS from text.
        for role, name in re.findall(r'^\s*- (button|link|heading|textbox|checkbox|combobox|tab|radio) "([^"\n]{1,70})"',data["content"],re.M):
            if re.search(r"@|\d{6}", name):
                continue
            selector = "role=" + role + "[name=" + json.dumps(name,ensure_ascii=False) + "s]"
            found[selector] = dict(name=name,type=role,selector=selector,alternatives=[],disabled=False)
    return list(found.values())[:300]


def page(c, key):
    try:
        data, _ = pair(safe_join(c.ws,"AI-信息采集"), key)
        url = urlsplit(data.get("url") or "")
        path = url.path or "/"
        if url.fragment.startswith("/"):
            path += "#" + url.fragment.split("?", 1)[0].split("#", 1)[0]
        return dict(key=key, path=path, elements=candidates(data))
    except (ValueError, OSError, TypeError, RuntimeError) as exc:
        raise BizException("请重新选择有效的 SNAP 页面") from exc


@router.get("/page")
def inspect(key:str, c:Context=Depends()):
    return ok(page(c,key))


class Request(a.Strict):
    pages:list[str] = Field(min_length=1,max_length=10)
    cases:list[str] = Field(default_factory=list,max_length=10)
    elements:list[str] = Field(default_factory=list,max_length=120)
    fragments:list[str] = Field(default_factory=list,max_length=20)
    requirement:str = ""
    modelId:str = ""


class PageLink(a.Strict):
    id: str = Field(min_length=1, max_length=64)
    revision: int = Field(default=0, ge=0)
    pages: list[str] = Field(max_length=10)


@router.get("/links")
def links(c:Context=Depends()):
    return ok(a.documents(c.db, c.pid, "webLink"))


@router.put("/links")
def link(body:PageLink, c:Context=Depends()):
    authorize(c.db, c.user, c.pid, write=True)
    case = a.manual(c.ws, [body.id])[0]
    for key in body.pages:
        page(c, key)
    try:
        data = a.put(c.db, c.pid, "webLink", body.model_dump())
        a.event(c.db, c.pid, c.user, "关联页面", case["title"])
        c.db.commit()
    except IntegrityError as exc:
        c.db.rollback()
        raise Conflict("关联已变更，请刷新后重试") from exc
    return ok(data)


def decode_steps(raw, elements, fragments, paths):
    try:
        obj=json.loads(clean(raw))
        steps=[a.Step.model_validate(s) for s in obj["steps"]]
        if not 1 <= len(steps) <= 100 or not any(s.action in ("visible","text") for s in steps):
            raise ValueError
        for s in steps:
            if s.action in a.UI and s.target in elements:
                s.target="@"+elements[s.target]
            elif s.action=="include" and s.target in fragments:
                s.target=fragments[s.target]
            elif s.action!="open" or s.target not in paths:
                raise ValueError
            if not isinstance(s.value,str) or (s.action=="fill" and not a.VAR.fullmatch(s.value)):
                raise ValueError
        return dict(name=str(obj["name"])[:100], notes=str(obj.get("notes",""))[:4000],
                    steps=[s.model_dump() for s in steps])
    except (KeyError,TypeError,ValueError) as exc:
        raise BizException("草稿缺少有效断言或引用了未知元素、路径、输入值，请补充页面元素后重试") from exc


@router.post("/design/{mode}")
async def design(mode:str, body:Request, c:Context=Depends()):
    authorize(c.db,c.user,c.pid,write=True)
    if mode not in ("business","automation"):
        raise BizException("未知的设计类型")
    pages=[page(c,key) for key in body.pages]
    cases=a.manual(c.ws,body.cases) if body.cases else []
    req_ids=set(x["requirement"] for x in cases if x["requirement"])
    if body.requirement:
        req_ids.add(body.requirement)
    reqs=[a.requirement(c.ws,key) for key in sorted(req_ids)]
    context=dict(pages=[p["path"] for p in pages],
                 requirements=[{k:r.get(k) for k in ("title","description","acceptance")} for r in reqs],
                 cases=[{k:r[k] for k in ("title","steps","expected","precondition")} for r in cases])
    skill=Path(__file__).parent/"skills"/("web-"+mode)/"SKILL.md"
    instructions=skill.read_text(encoding="utf-8").split("---",2)[-1]
    if mode=="business":
        context["controls"]=[[dict(name=e["name"],type=e["type"]) for e in p["elements"][:80]] for p in pages]
        instructions+="\n"+design_ai.PROMPT
        decoder=design_ai.parse
    else:
        elements={"E"+str(i):a.get(c.db,c.pid,"element",key) for i,key in enumerate(body.elements)}
        fragments={"F"+str(i):a.get(c.db,c.pid,"fragment",key) for i,key in enumerate(body.fragments)}
        if not elements:
            raise BizException("请先从采集页面保存需要的元素")
        context["elements"]={k:v["name"] for k,v in elements.items()}
        context["fragments"]={k:v["name"] for k,v in fragments.items()}
        def decoder(raw):
            return decode_steps(raw,{k:v["id"] for k,v in elements.items()},
                                {k:v["id"] for k,v in fragments.items()},context["pages"])
    if len(a.dump(context))>30000:
        raise BizException("设计材料过长，请减少所选页面或用例")
    config=resolve_for_chat(c.db,body.modelId)
    return ok(await design_ai.generate(config,context,instructions=instructions,decoder=decoder))
