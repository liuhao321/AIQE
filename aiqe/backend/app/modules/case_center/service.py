"""用例中心复用项目 Markdown、自动化 YAML 索引和现有计划执行器。"""
import hashlib
import json
import re
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from threading import RLock

import yaml

from app.common import tool_cli
from app.core.exceptions import BizException, Conflict, NotFound
from app.modules.automation_flow import service as flows
from app.modules.automation_plan import service as plans
from app.modules.dashboard_stats.service import _parse_case_fields, _split_markdown_cases
from app.modules.environment import service as environments
from app.modules.requirement import service as requirements
from . import tree as case_tree
from app.modules.testcase import service as cases
from app.modules.workspace import versions
from .schemas import CaseIn, PlanIn

_lock = RLock()
MANUAL = "AI-测试用例"
AUTO = "AI-自动化测试用例"


def _under(root: Path, rel: str) -> Path:
    path = root / rel
    if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
        raise BizException("文件必须位于当前项目目录内")
    return path


def _write(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name("." + uuid.uuid4().hex + ".tmp")
    try:
        temp.write_text(content, encoding="utf-8")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def _revision(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _manual_text(cid: str, row: CaseIn) -> str:
    def cell(s):
        return s.replace("|", "&#124;").replace("\n", "<br>")
    lines = [f"## TC_{cid} {row.title}", "", "| 字段 | 值 |", "| --- | --- |"]
    for title, value in [("测试模块", row.module), ("所属目录", getattr(row, "nodeId", "")),
                         ("优先级", row.priority), ("关联需求", row.requirement),
                         ("执行状态", row.result), ("前置条件", row.precondition),
                         ("测试步骤", row.steps), ("预期结果", row.expected)]:
        lines.append(f"| {title} | {cell(value)} |")
    return "\n".join(lines) + "\n"


def _manual(root: Path):
    stored=versions.snapshots(root.parent,MANUAL)
    for path in set(root.rglob("*")) | {root/name for name in stored}:
        saved=stored.get(path.name) if path.parent==root else None
        if (not path.is_file() and saved is None) or path.suffix.lower() not in (".md", ".markdown", ".yaml", ".yml"):
            continue
        if not path.resolve().is_relative_to(root.resolve()):
            continue
        try:
            raw = saved if saved is not None else path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            continue
        for i, block in enumerate(_split_markdown_cases(raw)):
            heading = block.splitlines()[0].lstrip("# ").strip()
            fields = {k: s.replace("<br>", "\n").replace("&#124;", "|")
                      for k, s in _parse_case_fields(block).items()}
            if not re.search(r"^TC_|案例|用例|测试", heading) and not {"用例编号", "用例名称"}.intersection(fields):
                continue
            match = re.fullmatch(r"TC_([0-9a-f]{32}) (.+)", heading)
            managed = bool(match and path == root / f"TC_{match[1]}.md" and raw == block)
            yield dict(id=match[1] if managed else f"{path.relative_to(root)}#{i}",
                       title=match[2] if managed else fields.get("用例名称", heading),
                       priority=fields.get("优先级", "P2"), module=fields.get("测试模块") or fields.get("模块") or path.parent.name,
                       precondition=fields.get("前置条件", ""), steps=fields.get("测试步骤", ""),
                       expected=fields.get("预期结果", ""), result=fields.get("执行状态", "pending"),
                       requirement=fields.get("关联需求", ""), nodeId=fields.get("所属目录", ""), revision=_revision(raw),
                       editable=managed, source="" if managed else block, updated=path.stat().st_mtime_ns // 1000000 if path.exists() else 0)


def _lines(value):
    return "\n".join(map(str, value)) if isinstance(value, list) else str(value or "")


def _pairs(items):
    if isinstance(items, dict):
        return items
    return {str(i.get("name")): str(i.get("value", "")) for i in items or []
            if isinstance(i, dict) and i.get("name")}


def _auto(root, cid, entry):
    path = _under(root, cases._validate_rel_path(entry["case_path"]))
    meta = cases._read_case_meta(path)
    data = meta["data"]
    content = data.get("case_content") or {}
    req = content.get("request") or {}
    return dict(id=cid, title=data.get("case_title") or cid, priority=data.get("case_priority") or "P2",
                module=path.parent.name, precondition=_lines(data.get("case_precondition")),
                requirement=data.get("requirement_id", ""), nodeId="", target=req.get("url") or data.get("target", ""),
                method=req.get("method", "GET"), headers=_pairs(req.get("headers")),
                params=_pairs(req.get("urlParams")), body=_pairs(req.get("bodyParams")),
                steps=_lines(content.get("steps")), expected=_lines(content.get("expected") or data.get("expected")),
                updated=path.stat().st_mtime_ns // 1000000, revision=_revision(meta["raw"]),
                editable=data.get("managed_by") == "case-center", source="")


def _library_root(ws, kind):
    return _under(Path(ws).resolve(), MANUAL if kind == "manual" else f"{AUTO}/{kind}")


def _draft_folder(ws):
    return _under(requirements._folder(ws), "用例草稿")


def _active_requirement(ws, rid, version):
    req = requirements._read(requirements._folder(ws) / f"{rid}.yaml")
    if req.status == "archived" or version != req.version:
        raise Conflict("需求已更新或归档，请基于最新需求重新设计")
    return req


def _read_draft(path):
    if path.is_symlink() or not path.is_file():
        raise NotFound("未找到用例草稿")
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(record, dict) or record.get("id") != path.stem or not re.fullmatch(
                r"[0-9a-f]{32}", path.stem):
            raise ValueError()
        case = CaseIn.model_validate(record["case"])
        if not case.requirement or not record.get("version"):
            raise ValueError()
        return record
    except (KeyError, ValueError, OSError) as exc:
        raise BizException("草稿格式错误") from exc


def propose(ws, body):
    with _lock:
        _active_requirement(ws, body.requirement, body.version)
        folder = _draft_folder(ws)
        if any(not case.steps for case in body.cases):
            raise BizException("每条草稿都需要测试步骤")
        count = 0
        for case in body.cases:
            data = {k: getattr(case, k) for k in ("title", "priority", "module", "nodeId", "steps", "expected", "precondition")}
            data["requirement"] = body.requirement
            key = _revision(body.version + json.dumps(data, sort_keys=True))[:32]
            path = _under(folder, key + ".json")
            if not path.exists():
                record = dict(id=key, version=body.version, case=data, status="pending")
                _write(path, json.dumps(record, ensure_ascii=False, indent=2))
                count += 1
        return {"added": count}


def _pending(ws, problems):
    drafts = []
    for path in _draft_folder(ws).glob("*.json"):
        try:
            record = _read_draft(path)
            if record["status"] == "pending":
                drafts.append(dict(record["case"], id=record["id"], version=record["version"]))
        except (BizException, KeyError):
            problems.append(path.name)
    return drafts


def review(ws, key, body, reviewer):
    if not re.fullmatch("[a-f0-9]{32}", key):
        raise NotFound("未找到用例草稿")
    with _lock:
        path = _under(_draft_folder(ws), key + ".json")
        record = _read_draft(path)
        if record["status"] != "pending":
            raise Conflict("草稿已处理，请刷新")
        if body.action == "approve":
            row = body.case
            rid = record["case"]["requirement"]
            _active_requirement(ws, rid, record["version"])
            if not row or not row.steps or rid != row.requirement:
                raise BizException("请检查关联需求及步骤")
            row.result = "pending"
            row.nodeId, row.module = _resolve_node(ws, row.nodeId, row.module)
            target = _under(_library_root(ws, "manual"), f"TC_{key}.md")
            content = _manual_text(key, row)
            if target.exists() and target.read_text(encoding="utf-8") != content:
                raise Conflict("相同编号的用例已存在，未覆盖")
            if not target.exists():
                versions.publish(target,content,"missing",reviewer)
            record["approvedCase"] = key
        record.update(status=body.action, reviewer=reviewer, reviewedAt=datetime.now().isoformat())
        _write(path, json.dumps(record, ensure_ascii=False, indent=2))
        return {"id": key}


def library(ws, kind):
    root = _library_root(ws, kind)
    problems, items, drafts = [], [], []
    with _lock:
        if kind == "manual":
            items = list(_manual(root))
            drafts = _pending(ws, problems)
        else:
            for cid, entry in cases._read_index(root).items():
                try:
                    items.append(_auto(root, cid, entry))
                except (BizException, OSError, KeyError, AttributeError, TypeError):
                    problems.append(str(cid))
    items.sort(key=lambda r: r["updated"], reverse=True)
    tools = {"web": tool_cli.web_cli_cmd, "app": tool_cli.android_cli_cmd, "api": tool_cli.api_cli_cmd}
    missing = []
    if kind in tools:
        for cmd in (tools[kind](), tool_cli.test_runner_cmd()):
            if not shutil.which(cmd) and not any(shutil.which(cmd, path=str(d)) for d in tool_cli.tool_path_dirs()):
                missing.append(cmd)
    return {"items": items, "drafts": drafts, "invalid": problems, "missingTools": missing}


def coverage(ws):
    """只返回关联计数，避免把用例正文、请求参数带到需求页面。"""
    counts, incomplete = {}, []
    for kind in ("manual", "web", "app", "api"):
        try:
            found = library(ws, kind)
        except (BizException, OSError):
            incomplete.append(kind)
            continue
        if found["invalid"]:
            incomplete.append(kind)
        for label, rows in ((kind, found["items"]), ("draft", found["drafts"])):
            for row in rows:
                rid = row["requirement"]
                if isinstance(rid, str) and rid:
                    count = counts.setdefault(rid, {})
                    count[label] = count.get(label, 0) + 1
    return {"counts": counts, "incomplete": incomplete}


def _dump(data):
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False)


def _request(row):
    def pairs(values):
        return [{"name": k, "value": v, "desc": ""} for k, v in values.items()]
    return {"method": row.method, "url": row.target, "headers": pairs(row.headers),
            "urlParams": pairs(row.params), "bodyParams": pairs(row.body)}


def _resolve_node(ws, node_id, module):
    """校验用例目录 nodeId，并按目录名回填测试模块。"""
    node_id = (node_id or "").strip()
    text_module = (module or "").strip()
    if node_id:
        chain = case_tree.path_of(case_tree.nodes_for_workspace(ws), node_id)
        if not chain:
            raise BizException("所选用例目录不存在，请刷新后重选")
        leaf = re.sub(r"[^\w一-龥 ()-]", "", chain[-1]["name"])[:64].strip()
        return node_id, leaf or "未分类"
    if not text_module:
        raise BizException("请填写模块或选择用例目录")
    return "", text_module


def save(ws, kind, body: CaseIn, cid=None):
    if kind != "api" and not body.steps:
        raise BizException("请填写测试步骤")
    if kind == "api" and not body.target:
        raise BizException("请填写请求地址")
    if body.requirement and not any(r["id"] == body.requirement for r in requirements.list_items(ws)["items"]):
        raise BizException("当前项目没有这条需求")
    if kind == "manual":
        body.nodeId, body.module = _resolve_node(ws, body.nodeId, body.module)
    elif not body.module:
        raise BizException("请填写模块")
    root = _library_root(ws, kind)
    with _lock:
        if cid is not None and not re.fullmatch("[0-9a-f]{32}", cid):
            raise NotFound("未找到用例")
        creating = cid is None
        cid = cid or uuid.uuid4().hex
        if kind == "manual":
            path = _under(root, f"TC_{cid}.md")
            if not creating:
                original = next((r for r in _manual(root) if r["id"] == cid and r["editable"]), None)
                if not original or original["revision"] != body.revision:
                    raise Conflict("用例已变化，请刷新后重新编辑")
            versions.publish(path,_manual_text(cid,body),"missing" if creating else body.revision)
            return {"id": cid}

        idx_file = _under(root, "_index.yaml")
        index = cases._read_index(root)
        if idx_file.exists() and not index and idx_file.read_text(encoding="utf-8-sig").strip() not in ("", "{}"):
            raise BizException("自动化用例索引为空或格式异常，未覆盖原文件")
        rel = f"{body.module}/{cid}.yaml"
        path = _under(root, rel)
        if not creating:
            if cid not in index:
                raise NotFound("当前项目中未找到用例")
            old = _auto(root, cid, index[cid])
            if not old["editable"] or old["revision"] != body.revision or old["module"] != body.module:
                raise Conflict("用例已变化或由外部管理，请刷新后检查")
        prev = path.read_text(encoding="utf-8") if path.exists() else None
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        summary = dict(case_id=cid, case_type=kind, case_title=body.title,
                       case_priority=body.priority, updated_at=now)
        expected = body.expected.splitlines()
        content = {"expected": expected, "steps": body.steps.splitlines()}
        if kind == "api":
            content["request"] = _request(body)
        data = dict(summary, case_content=content, case_precondition=body.precondition,
                    requirement_id=body.requirement, target=body.target,
                    managed_by="case-center", expected=expected)
        index[cid] = dict(summary, case_path=rel)
        _write(path, _dump(data))
        try:
            _write(idx_file, _dump(index))
        except OSError:
            if prev is None:
                path.unlink(missing_ok=True)
            else:
                _write(path, prev)
            raise
        return {"id": cid}


def _task(kind, item):
    parts = []
    if item["precondition"]:
        parts.append("前置条件：" + item["precondition"])
    if kind == "api":
        req = {k: item[k] for k in ("method", "target", "headers", "params", "body")}
        parts.append("按以下配置发起请求：\n" + json.dumps(req, ensure_ascii=False, indent=2))
    elif item["target"]:
        parts.append(("打开网页：" if kind == "web" else "启动 Android 应用：") + item["target"])
    if item["steps"]:
        parts.append(item["steps"])
    if item["expected"]:
        parts.append("逐项验证预期结果：\n" + item["expected"])
    return {"type": kind, "source_id": item["id"], "title": item["title"],
            "detail": "\n".join(parts), "input": [], "output": []}


def generate_plan(ws, kind, body: PlanIn):
    name = body.name.strip()
    if not name or len(set(body.ids)) != len(body.ids):
        raise BizException("请填写计划名称并选择不重复的用例")
    env = next((e for e in environments.list_environments(ws) if e["key"] == body.environment), None)
    if not env or not env["enabled"]:
        raise BizException("所选环境不存在或已禁用")
    with _lock:
        items = {x["id"]: x for x in library(ws, kind)["items"]}
        if any(cid not in items for cid in body.ids):
            raise NotFound("所选用例不存在，请刷新后重试")
        tasks = [_task(kind, items[cid]) for cid in body.ids]
        desc = f"{kind.upper()} 自动化 · {len(tasks)} 条用例 · 创建时的步骤快照"
        flow = flows.create_flow(ws, name, desc)
        plan = None
        try:
            flows.update_flow(ws, flow["id"], name, desc, [
                {"id": uuid.uuid4().hex, "title": name, "tasks": tasks, "priority": "medium", "tags": [kind]}
            ])
            plan = plans.create_plan(ws, name, desc)
            ref = {"sourceFlowId": flow["id"], "sourceFlowFile": flow["id"] + ".yaml",
                   "name": name, "tags": [kind]}
            plans.update_plan(ws, plan["id"], name, desc, "medium", body.environment, "serial", [ref], None)
        except Exception:
            if plan:
                plans.delete_plan(ws, plan["id"])
            flows.delete_flow(ws, flow["id"])
            raise
        return {"planId": plan["id"], "flowId": flow["id"]}

