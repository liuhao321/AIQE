"""Project Android inventory and read-only SNAP capture."""
import base64
import io
import re
import subprocess
import uuid
from collections import Counter
from threading import Lock

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import Response
from PIL import Image, ImageDraw
from pydantic import Field
from sqlalchemy import text

from app.common.response import ok
from app.core.exceptions import BizException, Conflict, Forbidden
from app.modules.project.access import admin, authorize
from . import assets as a
from .router import Context

router = APIRouter(prefix="/studio/{project_id}/mobile", tags=["mobile"])
capture_lock = Lock()
SERIAL = r"^[a-zA-Z0-9_][a-zA-Z0-9_.:-]{0,119}$"


def adb(*args):
    try:
        return subprocess.run(["adb", *args], capture_output=True, check=True, timeout=25,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except FileNotFoundError:
        raise BizException("平台主机未安装 ADB，请配置 Android platform-tools")
    except (subprocess.SubprocessError, OSError):
        raise BizException("ADB 操作失败，请检查设备连接、调试授权和屏幕状态")


def discover():
    items = []
    for line in adb("devices", "-l").decode(errors="replace").splitlines():
        parts = line.split()
        if len(parts) < 2 or not re.fullmatch(SERIAL, parts[0]) or parts[1] not in ("device","offline","unauthorized"):
            continue
        model = next((s[6:] for s in parts if s.startswith("model:")), "")
        items.append(dict(serial=parts[0], state=parts[1], model=model))
    return items


class Device(a.Strict):
    id: str = Field("", pattern=r"^([a-f0-9]{32})?$")
    revision: int = 0
    name: str = Field(min_length=1, max_length=80)
    serial: str = Field(pattern=SERIAL)
    node: str = Field("", pattern=r"^([a-f0-9]{32})?$")
    package: str = Field("", pattern=r"^[a-zA-Z0-9_.]{0,160}$")
    enabled: bool = True


@router.get("/devices")
def devices(c:Context=Depends()):
    rows = a.documents(c.db,c.pid,"androidDevice")
    available, error = [], ""
    if admin(c.user) or any(not d["node"] for d in rows):
        try:
            available = discover()
        except BizException as exc:
            error = exc.message
    return ok(dict(items=rows, canDiscover=admin(c.user), error=error,
                   detected=available if admin(c.user) else [x for x in available if any(
                       not d["node"] and x["serial"]==d["serial"] for d in rows)]))


@router.put("/devices")
def register(body:Device,c:Context=Depends()):
    c.manage()
    if not body.name.strip() or bool(body.id)!=bool(body.revision):
        raise BizException("请填写设备名称并核对版本")
    c.db.execute(text("SELECT id FROM projects WHERE id=:p FOR UPDATE"),dict(p=c.pid))
    old = a.get(c.db,c.pid,"androidDevice",body.id) if body.id else {}
    if not admin(c.user) and (not body.node or (old and not old["node"])):
        raise Forbidden("平台主机上的设备由超级管理员分配")
    if body.node:
        a.get(c.db,c.pid,"node",body.node)
    elif old.get("serial")!=body.serial or old.get("node"):
        if not any(x["serial"]==body.serial for x in discover()):
            raise BizException("请从已检测设备中选择")
    for item in a.documents(c.db,c.pid,"androidDevice"):
        if item["id"]!=body.id and (item["node"]==body.node if body.node else
                                     not item["node"] and item["serial"]==body.serial):
            raise Conflict("设备或执行节点已绑定，请编辑已有记录")
    saved = a.put(c.db,c.pid,"androidDevice",body.model_dump())
    a.event(c.db,c.pid,c.user,"维护 Android 设备",body.name)
    c.db.commit()
    return ok(saved)


def delete_doc(c, kind, key, revision):
    result=c.db.execute(text("""DELETE FROM project_documents WHERE project_id=:p AND kind=:k
        AND doc_id=:i AND updated_at=:r"""),dict(p=c.pid,k=kind,i=key,r=revision))
    if not result.rowcount:
        raise Conflict("记录已变更，请刷新后重试")


@router.delete("/devices/{key}")
def unregister(key:str,revision:int,c:Context=Depends()):
    c.manage()
    item=a.get(c.db,c.pid,"androidDevice",key)
    if not item["node"] and not admin(c.user):
        raise Forbidden("请联系超级管理员")
    delete_doc(c,"androidDevice",key,revision)
    a.event(c.db,c.pid,c.user,"解除设备绑定",item["name"])
    c.db.commit()
    return ok(True)


def parse_capture(xml,png,package=""):
    if len(xml)>2_000_000 or len(png)>7_000_000:
        raise BizException("XML 最大 2 MB，截图最大 7 MB")
    try:
        root=ElementTree.fromstring(xml,forbid_dtd=True)
        image=Image.open(io.BytesIO(png),formats=["PNG","JPEG"])
        w,h=image.size
        if root.tag!="hierarchy" or w*h>12_000_000:
            raise ValueError
        image=image.convert("RGB")
    except (ElementTree.ParseError,DefusedXmlException,OSError,ValueError,Image.DecompressionBombError):
        raise BizException("请选择 Android UIAutomator XML 和对应的 PNG/JPEG 截图")
    if package and any(n.get("package")!=package for n in root):
        raise BizException("当前前台应用与登记包名不符，请切换到目标应用后采集")
    draw=ImageDraw.Draw(image)
    items=[]
    stack=[(node,0) for node in reversed(root)]
    while stack:
        node,depth=stack.pop()
        if len(items)>=3000 or depth>80:
            raise BizException("控件树过大，最多支持 3000 个控件和 80 层")
        stack.extend((ch,depth+1) for ch in reversed(node))
        attr=node.attrib
        kind=attr.get("class","View").split(".")[-1][:60]
        private=attr.get("password")=="true" or "edittext" in kind.lower() or attr.get("editable")=="true"
        nums=[int(x) for x in re.findall(r"-?\d{1,8}",attr.get("bounds",""))]
        box=nums if len(nums)==4 and 0<=nums[0]<nums[2]<=w and 0<=nums[1]<nums[3]<=h else []
        if private:
            if not box:
                raise BizException("输入框位置与截图尺寸不符，无法遮蔽，请重新采集")
            draw.rectangle(box,fill="#334155")
        rid=attr.get("resource-id","")[:300]
        desc="" if private else attr.get("content-desc","")[:180]
        label="" if private else attr.get("text","")[:120]
        items.append(dict(depth=depth,kind=kind,name=label or desc or rid.split("/")[-1] or kind,
                          rid=rid,desc=desc,box=box,clickable=attr.get("clickable")=="true"))
    if not items:
        raise BizException("未找到控件，请切换页面再试")
    counts=Counter(s for x in items for s in (x["rid"],"~"+x["desc"]) if s not in ("","~"))
    for item in items:
        item["selector"]=next((s for s in (item["rid"],"~"+item["desc"]) if counts[s]==1),"")
    out=io.BytesIO()
    image.save(out,"JPEG",quality=88)
    return items,out.getvalue(),w,h


def save_capture(c,name,device,xml,png,package=""):
    name="/".join(x.strip() for x in name.split("/") if x.strip())
    if not name or len(name)>120:
        raise BizException("请填写模块和页面名称，最多 120 字")
    items,image,w,h=parse_capture(xml,png,package)
    if len(image)>6_000_000 or len(a.dump(items).encode())>4_000_000:
        raise BizException("快照过大，请降低截图分辨率或减少页面控件")
    row=a.put(c.db,c.pid,"appSnap",dict(name=name,device=device,width=w,height=h,count=len(items)))
    a.put(c.db,c.pid,"appSnapData",dict(id=row["id"],items=items,image=base64.b64encode(image).decode()))
    a.event(c.db,c.pid,c.user,"采集 APP 页面",name)
    c.db.commit()
    return ok(row)


@router.post("/import")
def upload(name:str=Form(...),xml:UploadFile=File(...),image:UploadFile=File(...),c:Context=Depends()):
    authorize(c.db,c.user,c.pid,write=True)
    return save_capture(c,name,"文件导入",xml.file.read(2_000_001),image.file.read(7_000_001))


@router.post("/capture/{key}")
def capture(key:str,name:str,c:Context=Depends()):
    authorize(c.db,c.user,c.pid,write=True)
    d=a.get(c.db,c.pid,"androidDevice",key)
    if not d["enabled"] or d["node"]:
        raise BizException("请使用已启用的本机设备，远程设备可导入快照")
    if not capture_lock.acquire(False):
        raise Conflict("正在采集，请稍后再试")
    try:
        serial=d["serial"]
        if not any(x["serial"]==serial and x["state"]=="device" for x in discover()):
            raise BizException("设备未连接或未授权")
        dest="/data/local/tmp/aiqe_"+uuid.uuid4().hex+".xml"
        def cmd(*args):
            return adb("-s",serial,"exec-out",*args)
        try:
            cmd("uiautomator","dump",dest)
            xml=cmd("cat",dest)
            png=cmd("screencap","-p")
        finally:
            cmd("rm","-f",dest)
        return save_capture(c,name,d["name"],xml,png,d.get("package",""))
    finally:
        capture_lock.release()


@router.get("/pages")
def pages(c:Context=Depends()):
    return ok(a.documents(c.db,c.pid,"appSnap"))


@router.get("/pages/{key}")
def detail(key:str,c:Context=Depends()):
    return ok(a.get(c.db,c.pid,"appSnapData",key)["items"])


@router.get("/pages/{key}/image")
def screenshot(key:str,c:Context=Depends()):
    data=a.get(c.db,c.pid,"appSnapData",key)
    return Response(base64.b64decode(data["image"]),media_type="image/jpeg",headers={"Cache-Control":"no-store"})


@router.delete("/pages/{key}")
def remove_page(key:str,revision:int,c:Context=Depends()):
    authorize(c.db,c.user,c.pid,write=True)
    delete_doc(c,"appSnap",key,revision)
    delete_doc(c,"appSnapData",key,a.get(c.db,c.pid,"appSnapData",key)["revision"])
    a.event(c.db,c.pid,c.user,"删除 APP 快照",key)
    c.db.commit()
    return ok(True)
