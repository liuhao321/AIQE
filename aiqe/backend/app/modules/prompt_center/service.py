"""prompt_center 模块业务逻辑

表：prompts (id, name, content, created_at, updated_at)

- name     提示词名称（全局唯一，重复新增抛 Conflict）
- content  提示词正文（长文本）

提示词是**平台级**的常用系统提示词，不按项目隔离 —— 与「模型中心」口径一致。
"""
from __future__ import annotations

import time
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import BizException, Conflict, NotFound
from app.modules.prompt_center.schemas import MAX_CONTENT_LEN, MAX_NAME_LEN

_SELECT = """
    SELECT id, name, content, created_at, updated_at
    FROM prompts
"""


def _now_ms() -> int:
    return int(time.time() * 1000)


def _gen_id() -> str:
    """生成提示词 id（p + 时间戳 + 毫秒后 3 位）"""
    return "p" + datetime.now().strftime("%y%m%d%H%M%S") + str(int(time.time() * 1000))[-3:]


def _clean_name(raw: str | None) -> str:
    """名称：去首尾空白 → 非空校验 → 长度校验"""
    name = (raw or "").strip()
    if not name:
        raise BizException("请输入提示词名称")
    if len(name) > MAX_NAME_LEN:
        raise BizException(f"提示词名称不能超过 {MAX_NAME_LEN} 个字符")
    return name


def _clean_content(raw: str | None) -> str:
    """内容：非空校验 → 长度校验（正文原样保留，不 strip）"""
    content = raw or ""
    if not content.strip():
        raise BizException("请输入提示词内容")
    if len(content) > MAX_CONTENT_LEN:
        raise BizException(f"提示词内容不能超过 {MAX_CONTENT_LEN} 个字符")
    return content


def _row_to_dict(row) -> dict:
    return dict(row._mapping) if not isinstance(row, dict) else dict(row)


def list_prompts(db: Session) -> list[dict]:
    """列表：按更新时间倒序（刚改过的排最前）"""
    rows = db.execute(
        text(_SELECT + " ORDER BY updated_at DESC, created_at DESC")
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


def get_prompt(db: Session, prompt_id: str) -> dict:
    """详情"""
    row = db.execute(text(_SELECT + " WHERE id = :i"), {"i": prompt_id}).first()
    if not row:
        raise NotFound("提示词不存在")
    return _row_to_dict(row)


def create_prompt(db: Session, data: dict) -> dict:
    """新增提示词"""
    name = _clean_name(data.get("name"))
    content = _clean_content(data.get("content"))

    dup = db.execute(text("SELECT 1 FROM prompts WHERE name = :n LIMIT 1"), {"n": name}).first()
    if dup:
        raise Conflict(f"提示词名称「{name}」已存在")

    new_id = _gen_id()
    now = _now_ms()
    db.execute(
        text("""
            INSERT INTO prompts (id, name, content, created_at, updated_at)
            VALUES (:id, :n, :c, :ts, :ts)
        """),
        {"id": new_id, "n": name, "c": content, "ts": now},
    )
    db.commit()
    return get_prompt(db, new_id)


def update_prompt(db: Session, prompt_id: str, data: dict) -> dict:
    """编辑提示词（只更新传入的字段）"""
    current = get_prompt(db, prompt_id)

    sets: list[str] = []
    params: dict = {"id": prompt_id, "ts": _now_ms()}

    if "name" in data and data["name"] is not None:
        name = _clean_name(data["name"])
        if name != current["name"]:
            dup = db.execute(
                text("SELECT 1 FROM prompts WHERE name = :n AND id != :i LIMIT 1"),
                {"n": name, "i": prompt_id},
            ).first()
            if dup:
                raise Conflict(f"提示词名称「{name}」已存在")
        sets.append("name = :n")
        params["n"] = name

    if "content" in data and data["content"] is not None:
        content = _clean_content(data["content"])
        sets.append("content = :c")
        params["c"] = content

    if not sets:
        return current

    sets.append("updated_at = :ts")
    db.execute(text(f"UPDATE prompts SET {', '.join(sets)} WHERE id = :id"), params)
    db.commit()
    return get_prompt(db, prompt_id)


def delete_prompt(db: Session, prompt_id: str) -> None:
    """删除提示词"""
    get_prompt(db, prompt_id)  # 不存在直接抛 NotFound
    db.execute(text("DELETE FROM prompts WHERE id = :i"), {"i": prompt_id})
    db.commit()
