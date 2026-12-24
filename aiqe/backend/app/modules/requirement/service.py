"""每条需求单独保存为 YAML，归档保留内容。"""
import re
import time
import uuid
from pathlib import Path
from threading import Lock

import yaml
from app.modules.workspace import versions
from pydantic import ValidationError

from app.core.exceptions import BizException, Conflict, NotFound
from .schemas import Record, Requirement, Revision

DIR = "AI-需求管理"
_write_lock = Lock()


def _folder(workspace: str) -> Path:
    root = Path(workspace).resolve()
    folder = root / DIR
    if folder.resolve() != folder or (folder.exists() and not folder.is_dir()):
        raise BizException("需求目录异常，请检查项目工作空间")
    return folder


def _read(path: Path, stored=None) -> Record:
    if stored is None:
        stored=versions.snapshots(path.parent.parent,DIR)
    if path.is_symlink() or (path.name not in stored and not path.is_file()):
        raise NotFound("当前项目中没有这条需求")
    try:
        raw=stored[path.name] if path.name in stored else path.read_text(encoding="utf-8-sig")
        item = Record.model_validate(yaml.safe_load(raw))
        if item.id != path.stem:
            raise BizException("需求编号与文件名不一致")
        return item
    except (OSError, UnicodeError, yaml.YAMLError, ValidationError) as exc:
        raise BizException(f"无法读取需求文件 {path.name}") from exc


def list_items(workspace: str) -> dict:
    folder = _folder(workspace)
    items, invalid = [], []
    stored=versions.snapshots(workspace,DIR)
    for path in set(folder.glob("REQ-*.yaml")) | {folder/name for name in stored}:
        try:
            items.append(_read(path,stored).model_dump())
        except BizException:
            invalid.append(path.name)
    items.sort(key=lambda x: x["updatedAt"], reverse=True)
    return {"items": items, "invalidFiles": invalid}


def save(workspace: str, body: Requirement, item_id: str | None = None, *, on_publish=None) -> dict:
    folder = _folder(workspace)
    with _write_lock:
        now = time.time_ns() // 1_000_000
        created = now
        expected = "missing"
        review = None
        if item_id is not None:
            if not re.fullmatch(r"REQ-[0-9A-F]{12}", item_id):
                raise BizException("无效的需求编号")
            path=folder / f"{item_id}.yaml"
            expected=versions.digest(versions.disk(path))
            old = _read(path)
            if not isinstance(body, Revision) or body.version != old.version:
                raise Conflict("需求已经更新，请刷新列表后重新编辑")
            created = old.createdAt
            # 编辑需求时保留上一次评审意见（版本仍是最新则由前端判断为已评审，否则待复评）
            review = body.review if body.review is not None else old.review
        else:
            item_id = "REQ-" + uuid.uuid4().hex[:12].upper()
            if (folder / f"{item_id}.yaml").exists():
                raise Conflict("需求编号重复，请重试")
        data = dict(body.model_dump(), id=item_id, createdAt=created,
                    updatedAt=now, version=uuid.uuid4().hex, review=review)
        try:
            versions.publish(folder / f"{item_id}.yaml",yaml.safe_dump(data,allow_unicode=True,sort_keys=False),expected, before_export=(lambda db, pid: on_publish(db, pid, item_id)) if on_publish else None)
        except OSError as exc:
            raise BizException("需求保存失败，请检查工作目录的写入权限") from exc
        return data


def save_review(workspace: str, item_id: str, review: dict, expected_version: str) -> dict:
    """把 AI 评审结果写回需求：不改需求正文，只更新 review 与版本；版本变化则视为待复评。"""
    folder = _folder(workspace)
    with _write_lock:
        path = folder / f"{item_id}.yaml"
        expected = versions.digest(versions.disk(path))
        old = _read(path)
        if old.version != expected_version:
            raise Conflict("需求已更新，请刷新后重新评审")
        now = time.time_ns() // 1_000_000
        new_version = uuid.uuid4().hex
        data = dict(old.model_dump(), review=dict(review, version=new_version), version=new_version, updatedAt=now)
        try:
            versions.publish(path, yaml.safe_dump(data, allow_unicode=True, sort_keys=False), expected)
        except OSError as exc:
            raise BizException("评审结果保存失败，请检查工作目录的写入权限") from exc
        return data
