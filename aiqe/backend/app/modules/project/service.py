"""project 模块业务逻辑

表：projects（id, name, description, workspace_path, is_active, is_default, is_deleted, created_at, updated_at）

- 列表：只返回 is_active=1 AND is_deleted=0
- 默认项目可维护名称和说明，禁止停用或删除
- 删除为软删除（is_deleted=1）
- workspace_path 保存创建时分配的相对目录名，兼容迁移前的绝对路径。
- 所有新项目统一初始化标准目录

DB 中的 workspace_path 可能存在编码 mojibake（历史脏数据）；
读出后用 _fix_workspace_path() 校正到真实存在的目录。
"""
import re
import time
from datetime import datetime
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.modules.workspace.templates import apply_template
from app.core.exceptions import BizException, Conflict, Forbidden, NotFound

NAME_RE = re.compile(r"^[一-龥\w\s\-_.()]{1,100}$", re.UNICODE)

# 路径修复候选编码
_CJK_TEST_ENCS = ("utf-8", "gbk", "gb18030", "big5", "shift_jis")


def _has_surrogate(s: str) -> bool:
    return any(0xD800 <= ord(c) <= 0xDFFF for c in s)


def _fix_workspace_path(workspace_path: str | None) -> str | None:
    """仅尝试无损重解码旧路径。未初始化的工作空间不能按前缀猜测其他项目。"""
    if not workspace_path:
        return workspace_path
    p = Path(workspace_path)
    if not _has_surrogate(workspace_path) and p.exists():
        return str(p)
    if any(ord(ch) > 255 for ch in workspace_path):
        return workspace_path

    parts = Path(workspace_path).parts
    fixed_parts: list[str] = []
    changed = False
    for seg in parts:
        if not seg or all(ord(c) < 128 for c in seg):
            fixed_parts.append(seg)
            continue
        b = seg.encode("latin1", errors="ignore")
        decoded = None
        for enc in _CJK_TEST_ENCS:
            try:
                cand = b.decode(enc)
                if any("一" <= c <= "鿿" for c in cand):
                    decoded = cand
                    break
            except Exception:
                continue
        if decoded is None:
            fixed_parts.append(seg)
        else:
            fixed_parts.append(decoded)
            changed = True
    if changed:
        new_path = str(Path(*fixed_parts))
        if Path(new_path).exists():
            return new_path

    return workspace_path


def _now_ms() -> int:
    return int(time.time() * 1000)


def resolve_workspace(stored: str | None) -> str:
    """只在业务服务边界解析目录。已存在的旧绝对路径保持兼容。"""
    if not stored:
        return ""
    path = Path(stored)
    if path.is_absolute():
        return _fix_workspace_path(stored)
    root = settings.workspace_root_path
    target = root / stored
    if target.parent != root or target.resolve() != target or target == root:
        raise BizException("项目工作目录超出根目录或指向了其他位置")
    return str(target)


def directory_name(name: str) -> str:
    if (not name or name.startswith(".") or name.endswith((".", " ")) or
        re.search(r'[\\/:*?"<>|\x00-\x1f]', name) or
        re.match(r"^(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)", name, re.I)):
        raise BizException("请使用可作为文件夹名称的项目名，避免特殊字符、保留名与首尾句点")
    return name


def _row_to_dict(row) -> dict:
    d = dict(row._mapping) if not isinstance(row, dict) else dict(row)
    d["workspace_path"] = resolve_workspace(d.get("workspace_path"))
    if d["workspace_path"]:
        path=Path(d["workspace_path"])
        d["workspace_label"] = ("workspace/" + path.name if path.parent == settings.workspace_root_path
                                else path.name)
    return d


def _gen_id() -> str:
    return "p" + datetime.now().strftime("%y%m%d%H%M%S") + str(int(time.time() * 1000))[-3:]


# ---------- 列表（只返回启用的，未软删的） ----------
def list_projects(db: Session) -> list[dict]:
    """列表：只返回启用的（is_active=1）且未软删的"""
    rows = db.execute(
        text("""
            SELECT id, name, description, workspace_path,
                   is_active, is_default, created_at, updated_at
            FROM projects
            WHERE is_deleted = 0 AND is_active = 1
            ORDER BY is_default DESC, created_at DESC, id DESC
        """)
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


# ---------- 详情 ----------
def get_project(db: Session, project_id: str) -> dict:
    row = db.execute(
        text("""
            SELECT id, name, description, workspace_path,
                   is_active, is_default, created_at, updated_at
            FROM projects
            WHERE id = :i AND is_deleted = 0
        """),
        {"i": project_id},
    ).first()
    if not row:
        raise NotFound("项目不存在")
    return _row_to_dict(row)


def _check_workspace(db: Session, path: str, project_id: str | None = None) -> None:
    """项目独占目录，父子目录也会通过文件树相互暴露。"""
    target = Path(path).resolve()
    if target.exists() and not target.is_dir():
        raise BizException("工作空间必须是目录")
    rows = db.execute(text(
        "SELECT id, name, workspace_path, is_deleted FROM projects FOR UPDATE"
    )).mappings()
    for row in rows:
        if row["id"] == project_id or not row["workspace_path"]:
            continue
        other = Path(resolve_workspace(row["workspace_path"])).resolve()
        if target.is_relative_to(other) or other.is_relative_to(target):
            if row["is_deleted"]:
                if not other.exists():
                    continue
                raise Conflict("同名目录仍保留已删除项目的数据，请使用其他项目名")
            raise Conflict("该名称对应的目录已被占用，请使用其他项目名")


def ensure_default_project(db: Session, user: dict) -> dict:
    """仅在没有启用项目时补一个空白项目，不能复用已停用项目的目录。"""
    from sqlalchemy.exc import IntegrityError, OperationalError
    from uuid import uuid4

    from .access import visible, assign_owner
    db.execute(text("SELECT id FROM users WHERE id=:id FOR UPDATE"), {"id": user["id"]})
    active = visible(db, user)
    if active:
        return active[0]

    # 新目录使用独立名称，避免接管工作空间里已有的同名文件。
    key = uuid4().hex
    existing = db.execute(text("SELECT name,workspace_path FROM projects FOR UPDATE")).all()
    names = {r.name for r in existing}
    occupied = {Path(resolve_workspace(r.workspace_path)) for r in existing if r.workspace_path}
    name = "默认项目"
    number = 1
    root = settings.workspace_root_path
    while name in names or root/name in occupied or (root/name).exists() or (root/name).is_symlink():
        number += 1
        name = f"默认项目 ({number})"

    workspace = root / name
    _check_workspace(db, str(workspace))
    # 空表并发创建时由唯一索引裁决。冲突后重新读已提交的数据。
    try:
        db.execute(text("""
            INSERT INTO projects
                (id, name, description, workspace_path, is_active, is_default, is_deleted, created_at, updated_at)
            VALUES
                (:id, :name, '', :path, 1, 0, 0, :now, :now)
        """), {"id": key, "name": name, "path": name, "now": _now_ms()})
        assign_owner(db, user["id"], key, True)
        workspace.mkdir(parents=True, exist_ok=False)
        apply_template(str(workspace), "standard")
        db.commit()
    except OSError as exc:
        db.rollback()
        raise BizException("无法创建默认项目工作目录，请检查工作空间根目录") from exc
    except (IntegrityError, OperationalError):
        db.rollback()
        active = visible(db, user)
        if active:
            return active[0]
        raise
    return visible(db, user)[0]


# ---------- 新建 ----------
def create_project(db: Session, data: dict, owner_id: str | None = None) -> dict:
    name = (data.get("name") or "").strip()
    description = (data.get("description") or "").strip()
    if "workspace_path" in data:
        raise BizException("项目目录由平台自动分配")

    if not name:
        raise BizException("请输入项目名称")
    if len(name) > 100:
        raise BizException("项目名称不能超过 100 字符")

    # 唯一性（同名校验，忽略软删的）
    exists = db.execute(
        text("SELECT 1 FROM projects WHERE name = :n AND is_deleted = 0"),
        {"n": name},
    ).first()
    if exists:
        raise Conflict(f"项目名称「{name}」已存在")

    workspace_path = directory_name(name)
    target = settings.workspace_root_path / workspace_path
    _check_workspace(db, str(target))
    try:
        target.mkdir(parents=True,exist_ok=False)
        apply_template(str(target), "standard")
    except FileExistsError as exc:
        raise Conflict("同名工作目录已存在，为保护现有文件，请使用其他项目名") from exc
    except OSError as exc:
        raise BizException("项目目录创建失败，请检查工作空间根目录和写入权限") from exc

    new_id = _gen_id()
    now = _now_ms()
    db.execute(
        text("""
            INSERT INTO projects
                (id, name, description, workspace_path, is_active, is_default, is_deleted, created_at, updated_at)
            VALUES
                (:id, :n, :d, :w, 1, 0, 0, :ts, :ts)
        """),
        {"id": new_id, "n": name, "d": description, "w": workspace_path, "ts": now},
    )
    if owner_id:
        from .access import assign_owner
        assign_owner(db, owner_id, new_id, data.get("makeDefault"))
    db.commit()

    return get_project(db, new_id)




# ---------- 更新 ----------
def update_project(db: Session, project_id: str, data: dict, personal_default=None) -> dict:
    cur = db.execute(
        text("SELECT id, name, is_default FROM projects WHERE id = :i AND is_deleted = 0 FOR UPDATE"),
        {"i": project_id},
    ).first()
    if not cur:
        raise NotFound("项目不存在")
    cur_d = _row_to_dict(cur)
    if (cur_d["is_default"] if personal_default is None else personal_default) and data.get("is_active") is False:
        raise Forbidden("默认项目不能停用，请先设置其他默认项目")

    sets, params = [], {"id": project_id, "ts": _now_ms()}
    if "name" in data and data["name"] is not None:
        name = data["name"].strip()
        if not name:
            raise BizException("项目名称不能为空")
        # 重名校验
        dup = db.execute(
            text("SELECT 1 FROM projects WHERE name = :n AND id != :i AND is_deleted = 0"),
            {"n": name, "i": project_id},
        ).first()
        if dup:
            raise Conflict(f"项目名称「{name}」已存在")
        sets.append("name = :n"); params["n"] = name
    if "description" in data and data["description"] is not None:
        sets.append("description = :d"); params["d"] = data["description"].strip()
    if "workspace_path" in data:
        raise BizException("项目工作目录不可修改")
    if "is_active" in data and data["is_active"] is not None:
        sets.append("is_active = :a"); params["a"] = 1 if data["is_active"] else 0
    sets.append("updated_at = :ts")

    if len(sets) == 1:  # 只有 updated_at
        return get_project(db, project_id)

    db.execute(
        text(f"UPDATE projects SET {', '.join(sets)} WHERE id = :id"),
        params,
    )
    db.commit()
    return get_project(db, project_id)


# ---------- 软删除（默认项目禁止删除） ----------
def delete_project(db: Session, project_id: str, personal_default=None) -> None:
    row = db.execute(
        text("SELECT id, name, is_default FROM projects WHERE id = :i AND is_deleted = 0 FOR UPDATE"),
        {"i": project_id},
    ).first()
    if not row:
        raise NotFound("项目不存在")
    protected = row._mapping["is_default"] if personal_default is None else personal_default
    if protected:
        raise Forbidden("默认项目禁止删除")
    db.execute(
        text("UPDATE projects SET is_deleted = 1, updated_at = :ts WHERE id = :i"),
        {"i": project_id, "ts": _now_ms()},
    )
    db.commit()
