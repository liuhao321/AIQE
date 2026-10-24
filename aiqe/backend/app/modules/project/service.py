"""project 模块业务逻辑

表：projects（id, name, description, workspace_path, is_active, is_default, is_deleted, created_at, updated_at）

- 列表：只返回 is_active=1 AND is_deleted=0
- 默认项目（is_default=1）禁止编辑/删除
- 删除为软删除（is_deleted=1）
- workspace_path：
    - 未填写 → 默认 = WORKSPACE_ROOT/<name>（详见 app/config.py）
    - 已填写 → 使用填写值
- 新建项目成功后，自动调用 workspace 模块初始化预置目录树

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
from app.core.exceptions import BizException, Conflict, Forbidden, NotFound

NAME_RE = re.compile(r"^[一-龥\w\s\-_.()]{1,100}$", re.UNICODE)

# 路径修复候选编码
_CJK_TEST_ENCS = ("utf-8", "gbk", "gb18030", "big5", "shift_jis")


def _has_surrogate(s: str) -> bool:
    return any(0xD800 <= ord(c) <= 0xDFFF for c in s)


def _cjk_count(s: str) -> int:
    return sum(1 for c in s if "一" <= c <= "鿿")


def _fix_workspace_path(workspace_path: str | None) -> str | None:
    """校正 DB 中可能的 mojibake 路径，返回真实存在的目录路径。

    策略：
      1) 含 surrogate → 跳到策略 2
      2) 父目录存在 → 扫所有子目录，挑"无 surrogate + 前缀匹配 + CJK 字符最多"
      3) 原值存在且无 surrogate → 直接用
      4) latin1→CJK 重新解码路径段 → 存在 → 用
    """
    if not workspace_path:
        return workspace_path
    p = Path(workspace_path)

    if not _has_surrogate(workspace_path) and p.exists():
        return str(p)

    # 策略 2：扫父目录
    try:
        parent = p.parent
        if parent.exists() and parent.is_dir():
            target_bytes = p.name.encode("latin1", errors="ignore")
            prefix = target_bytes[:max(4, len(target_bytes) - 3)]
            best: tuple[int, str] | None = None
            for entry in parent.iterdir():
                if not entry.is_dir():
                    continue
                if _has_surrogate(entry.name):
                    continue
                try:
                    cand_bytes = entry.name.encode("utf-8", errors="ignore")
                except Exception:
                    continue
                if not cand_bytes.startswith(prefix[:max(2, len(prefix) // 2)]):
                    continue
                cjk_score = _cjk_count(entry.name)
                if best is None or cjk_score > best[0]:
                    best = (cjk_score, str(entry))
            if best is not None:
                return best[1]
    except Exception:
        pass

    # 策略 3：latin1→CJK 重新解码路径段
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


def _row_to_dict(row) -> dict:
    d = dict(row._mapping) if not isinstance(row, dict) else dict(row)
    d["workspace_path"] = _fix_workspace_path(d.get("workspace_path"))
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
            ORDER BY is_default DESC, created_at DESC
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


# ---------- 新建 ----------
def create_project(db: Session, data: dict) -> dict:
    name = (data.get("name") or "").strip()
    description = (data.get("description") or "").strip()
    workspace_path = (data.get("workspace_path") or "").strip() or None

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

    # 默认 workspace_path：WORKSPACE_ROOT/<name>（详见 app/config.py）
    if not workspace_path:
        safe = re.sub(r'[\\/:*?"<>|]', "_", name)
        workspace_path = str(settings.workspace_root_path / safe)
        try:
            Path(workspace_path).mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise BizException(f"无法创建工作目录「{workspace_path}」：{e}") from e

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
    db.commit()

    # 自动初始化预置目录树（已存在的目录会跳过；目录创建失败不影响项目已落库）
    try:
        from app.modules.workspace import service as workspace_service
        workspace_service.init_workspace(workspace_path)
    except OSError as e:
        raise BizException(f"工作空间预置目录创建失败：{e}") from e

    return get_project(db, new_id)


# ---------- 更新（默认项目禁止编辑） ----------
def update_project(db: Session, project_id: str, data: dict) -> dict:
    cur = db.execute(
        text("SELECT id, name, is_default FROM projects WHERE id = :i AND is_deleted = 0"),
        {"i": project_id},
    ).first()
    if not cur:
        raise NotFound("项目不存在")
    cur_d = _row_to_dict(cur)
    if cur_d["is_default"]:
        raise Forbidden("默认项目禁止编辑")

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
    if "workspace_path" in data and data["workspace_path"] is not None:
        sets.append("workspace_path = :w"); params["w"] = data["workspace_path"].strip() or None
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
def delete_project(db: Session, project_id: str) -> None:
    row = db.execute(
        text("SELECT id, name, is_default FROM projects WHERE id = :i AND is_deleted = 0"),
        {"i": project_id},
    ).first()
    if not row:
        raise NotFound("项目不存在")
    if row._mapping["is_default"]:
        raise Forbidden("默认项目禁止删除")
    db.execute(
        text("UPDATE projects SET is_deleted = 1, updated_at = :ts WHERE id = :i"),
        {"i": project_id, "ts": _now_ms()},
    )
    db.commit()
