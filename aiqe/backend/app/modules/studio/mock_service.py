"""HTTP mocks are separate from offline assertion fixtures. No proxying or code execution."""
import asyncio
import hashlib
import hmac
import json
import re
import secrets
from typing import Literal
from fastapi import APIRouter,Depends,Request
from fastapi.responses import JSONResponse,Response
from pydantic import Field
from sqlalchemy import text
from app.core.exceptions import BizException,Conflict
from app.common.response import ok
from app.db.session import get_db
from app.modules.project.access import authorize
from .router import Context
from . import assets as a

router=APIRouter(tags=["mock-service"])
base="/studio/{project_id}/mocks"


class Rule(a.Strict):
    id:str=Field("",pattern=r"^([a-f0-9]{32})?$")
    revision:int=0
    name:str=Field(min_length=1,max_length=80)
    method:Literal["GET","POST","PUT","PATCH","DELETE"]="GET"
    path:str=Field(pattern=r"^/[-a-zA-Z0-9_./:]{0,220}$")
    priority:int=Field(50,ge=0,le=999)
    enabled:bool=True
    query:dict[str,str]=Field(default_factory=dict,max_length=40)
    headers:dict[str,str]=Field(default_factory=dict,max_length=40)
    body:dict=Field(default_factory=dict)
    status:int=Field(200,ge=200,le=599)
    delay:int=Field(0,ge=0,le=10000)
    responseHeaders:dict[str,str]=Field(default_factory=dict,max_length=20)
    response:object=None


def ordered(db,pid):
    return sorted(a.documents(db,pid,"mockRule"),key=lambda r:(-r["priority"],r["path"].count(":"),r["id"]))


@router.get(base)
def studio(c:Context=Depends()):
    authorize(c.db,c.user,c.pid,write=True)
    return ok(dict(rules=ordered(c.db,c.pid),logs=a.documents(c.db,c.pid,"mockHit")[:100],
                   active=bool(a.documents(c.db,c.pid,"mockKey"))))


def lock(c):
    c.db.execute(text("SELECT id FROM projects WHERE id=:p FOR UPDATE"),dict(p=c.pid))


@router.post(base+"/key")
def issue(c:Context=Depends()):
    c.manage()
    lock(c)
    token=secrets.token_urlsafe(32)
    old=a.documents(c.db,c.pid,"mockKey")
    a.put(c.db,c.pid,"mockKey",dict(id="access",revision=old[0]["revision"] if old else 0,
                                    digest=hashlib.sha256(token.encode()).hexdigest()))
    a.event(c.db,c.pid,c.user,"更新 Mock 访问密钥","HTTP")
    c.db.commit()
    return ok(token)


@router.delete(base+"/key")
def revoke(c:Context=Depends()):
    c.manage()
    lock(c)
    c.db.execute(text("DELETE FROM project_documents WHERE project_id=:p AND kind='mockKey'"),dict(p=c.pid))
    a.event(c.db,c.pid,c.user,"关闭 Mock 服务","HTTP")
    c.db.commit()
    return ok(True)


@router.put(base)
def save(rule:Rule,c:Context=Depends()):
    authorize(c.db,c.user,c.pid,write=True)
    if not rule.name.strip() or bool(rule.id)!=bool(rule.revision) or len(a.dump(rule.model_dump()).encode())>200000:
        raise BizException("请核对名称、版本和大小（最多 200 KB）")
    if 300<=rule.status<400 and rule.status!=304:
        raise BizException("Mock 服务不支持重定向")
    if any(k.lower() in ("authorization","cookie","x-mock-key","proxy-authorization") for k in rule.headers):
        raise BizException("请勿将访问凭据用作匹配条件")
    if any(not re.fullmatch(r"(?i)x-mock-result-[a-z0-9-]+|retry-after|etag",k)
           or not re.fullmatch(r"[ -~]{0,512}",v) for k,v in rule.responseHeaders.items()):
        raise BizException("响应头仅支持 X-Mock-Result-*、Retry-After、ETag 和可打印 ASCII 值")
    parts=rule.path.split("/")[1:]
    params=[x for x in parts if ":" in x]
    if (rule.path!="/" and any(x in ("",".","..") for x in parts)) or len(params)!=len(set(params)) or any(
            not re.fullmatch(r":[a-zA-Z_]\w*",x) for x in params):
        raise BizException("路径示例 /orders/:id，参数名不能重复")
    lock(c)
    for row in ordered(c.db,c.pid):
        if row["id"]!=rule.id and rule.enabled and row["enabled"] and all(
                row[k]==getattr(rule,k) for k in ("priority","method","path","query","headers","body")):
            raise Conflict("相同匹配条件已存在，请调整优先级")
    data=a.put(c.db,c.pid,"mockRule",rule.model_dump())
    a.event(c.db,c.pid,c.user,"维护 Mock 接口",rule.name)
    c.db.commit()
    return ok(data)


@router.delete(base+"/rules/{key}")
def delete(key:str,revision:int,c:Context=Depends()):
    authorize(c.db,c.user,c.pid,write=True)
    if not c.db.execute(text("""DELETE FROM project_documents WHERE project_id=:p AND kind='mockRule'
      AND doc_id=:k AND updated_at=:r"""),dict(p=c.pid,k=key,r=revision)).rowcount:
        raise Conflict("规则已变更，请刷新")
    a.event(c.db,c.pid,c.user,"删除 Mock 接口",key)
    c.db.commit()
    return ok(True)


def subset(expect,actual):
    if isinstance(expect,dict):
        return isinstance(actual,dict) and all(k in actual and subset(v,actual[k]) for k,v in expect.items())
    return type(expect) is type(actual) and expect==actual


def evaluate(rows,method,path,query,headers,body):
    parts=path.split("/")
    for r in rows:
        pattern=r["path"].split("/")
        if not r["enabled"] or method!=r["method"] or len(parts)!=len(pattern):
            continue
        if any(not val if key.startswith(":") else key!=val for key,val in zip(pattern,parts)):
            continue
        if not subset(r["query"],query) or any(headers.get(k.lower())!=v for k,v in r["headers"].items()):
            continue
        if r["body"] and not subset(r["body"],body):
            continue
        params={key[1:]:val for key,val in zip(pattern,parts) if key.startswith(":")}
        remaining=2_000_000
        def render(x):
            nonlocal remaining
            if isinstance(x,list):
                return [render(v) for v in x]
            if isinstance(x,dict):
                return {k:render(v) for k,v in x.items()}
            if isinstance(x,str):
                match=re.fullmatch(r"\{\{(path|query|body)\.([\w-]+)\}\}",x)
                if match:
                    obj={"path":params,"query":query,"body":body}[match[1]]
                    value=obj.get(match[2]) if isinstance(obj,dict) else None
                    remaining-=len(a.dump(value).encode())
                    if remaining<0:
                        raise BizException("动态响应超过 2 MB，请减少引用字段")
                    return value
            return x
        return r,render(r["response"])
    return None,{"message":"未匹配启用的 Mock 规则"}


class Example(a.Strict):
    method:str
    path:str
    query:dict[str,str]=Field(default_factory=dict)
    headers:dict[str,str]=Field(default_factory=dict)
    body:object=None


@router.post(base+"/preview")
def preview(data:Example,c:Context=Depends()):
    authorize(c.db,c.user,c.pid,write=True)
    rule,result=evaluate(ordered(c.db,c.pid),data.method,data.path,data.query,
                         {k.lower():v for k,v in data.headers.items()},data.body)
    return ok(dict(rule=rule["name"] if rule else None,status=rule["status"] if rule else 404,
                   headers=rule["responseHeaders"] if rule else {},delay=rule["delay"] if rule else 0,response=result))


@router.api_route("/mock/{project_id}/{path:path}",methods=["GET","POST","PUT","PATCH","DELETE"])
async def serve(project_id:str,path:str,request:Request,db=Depends(get_db)):
    token=request.headers.get("x-mock-key","")
    entry=db.execute(text("""SELECT d.payload FROM project_documents d JOIN projects p ON p.id=d.project_id
        WHERE d.project_id=:p AND d.kind='mockKey' AND d.doc_id='access'
        AND p.is_active=1 AND p.is_deleted=0"""),dict(p=project_id)).scalar()
    if not entry or not hmac.compare_digest(json.loads(entry)["digest"],hashlib.sha256(token.encode()).hexdigest()):
        return JSONResponse({"message":"Mock 未开启或访问密钥无效"},status_code=403)
    raw=bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>200000:
            return Response(status_code=413)
        raw.extend(chunk)
    try:
        body=json.loads(raw,parse_constant=lambda _:None) if raw else None
        if body is not None:
            a.dump(body)
    except (ValueError,RecursionError):
        return JSONResponse({"message":"请求正文须为 JSON"},status_code=400)
    rule,result=evaluate(ordered(db,project_id),request.method,"/"+path,dict(request.query_params),
                         request.headers,body)
    status=rule["status"] if rule else 404
    delay=rule["delay"] if rule else 0
    headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}
    if rule:
        headers.update(rule["responseHeaders"])
    # Keep only template paths and result metadata, never credentials or actual payloads.
    db.execute(text("SELECT id FROM projects WHERE id=:p FOR UPDATE"),dict(p=project_id))
    a.put(db,project_id,"mockHit",dict(method=request.method,path=rule["path"] if rule else "—",
          name=rule["name"] if rule else "未命中",status=status,delay=delay))
    db.execute(text("""DELETE FROM project_documents WHERE project_id=:p AND kind='mockHit'
       AND doc_id NOT IN (SELECT doc_id FROM (SELECT doc_id FROM project_documents
       WHERE project_id=:p AND kind='mockHit' ORDER BY updated_at DESC,doc_id LIMIT 100) AS recent)"""),dict(p=project_id))
    db.commit()
    if delay:
        await asyncio.sleep(delay/1000)
    if status in (204,205,304):
        return Response(status_code=status,headers=headers)
    return JSONResponse(result,status_code=status,headers=headers)
