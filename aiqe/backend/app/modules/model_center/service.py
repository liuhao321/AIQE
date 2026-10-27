"""model_center 模块业务逻辑

表：models（id, name, provider, model_code, base_url, api_key, is_default, created_at, updated_at）

- provider    接口类型（openai / anthropic / ...），决定用哪家的协议
- model_code  模型代码（实际调用时传的 model id，如 gpt-4）
- base_url    接口 base_url（如 https://api.openai.com/v1）
- api_key     密钥：**永不出现在任何响应里**（只返回脱敏串）
- is_default  是否默认；**同一个 provider 最多一个默认**

安全约定：
- 列表 / 详情都不返回 api_key 明文，只给脱敏串（见 mask_api_key）
- 更新时 api_key 传空 = 保持原值；传的值等于脱敏串也视为"没改"
"""
from __future__ import annotations

import time
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import BizException, Conflict, NotFound

# 接口类型白名单（与 chat/model_factory.py 的 _PROVIDERS 对齐）
PROVIDERS: list[dict] = [
    {"value": "openai",      "label": "OpenAI"},
    {"value": "anthropic",  "label": "Anthropic"},
    {"value": "deepseek",   "label": "DeepSeek"},
    {"value": "dashscope",  "label": "DashScope（阿里灵积）"},
    {"value": "moonshot",   "label": "Moonshot（Kimi）"},
    {"value": "volcengine", "label": "Volcengine（火山方舟）"},
    {"value": "gemini",     "label": "Gemini（Google）"},
    {"value": "xai",        "label": "xAI（Grok）"},
    {"value": "minimax",    "label": "MiniMax"},
    {"value": "ollama",     "label": "Ollama（本地）"},
]

_PROVIDER_VALUES = {p["value"] for p in PROVIDERS}

_SELECT = """
    SELECT id, name, provider, model_code, base_url, api_key,
           is_default, created_at, updated_at
    FROM models
"""


def _now_ms() -> int:
    return int(time.time() * 1000)


def _gen_id() -> str:
    """生成模型配置 id（m + 时间戳 + 毫秒后 3 位）"""
    return "m" + datetime.now().strftime("%y%m%d%H%M%S") + str(int(time.time() * 1000))[-3:]


def mask_api_key(key: str | None) -> str:
    """把密钥脱敏：前 3 位 + *** + 后 3 位（太短则只返回 ***）"""
    k = (key or "").strip()
    if not k:
        return ""
    if len(k) <= 6:
        return "***"
    return f"{k[:3]}***{k[-3:]}"


def _row_to_dict(row) -> dict:
    return dict(row._mapping) if not isinstance(row, dict) else dict(row)


def _normalize_provider(provider: str | None) -> str:
    p = (provider or "").strip().lower()
    if not p:
        raise BizException("请选择接口类型")
    if p not in _PROVIDER_VALUES:
        raise BizException(f"不支持的接口类型：{p}，可选：{'、'.join(sorted(_PROVIDER_VALUES))}")
    return p


def list_providers() -> list[dict]:
    """接口类型下拉选项"""
    return [dict(p) for p in PROVIDERS]


def list_models(db: Session) -> list[dict]:
    """列表：默认的排最前，其次按更新时间倒序"""
    rows = db.execute(
        text(_SELECT + " ORDER BY is_default DESC, updated_at DESC, created_at DESC")
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


def get_model(db: Session, model_id: str) -> dict:
    """详情"""
    row = db.execute(text(_SELECT + " WHERE id = :i"), {"i": model_id}).first()
    if not row:
        raise NotFound("模型不存在")
    return _row_to_dict(row)


def get_default_model(db: Session) -> dict | None:
    """默认模型：is_default=1 里最近更新的那条

    模型中心允许「每个接口类型一个默认」，所以默认可能有多个；
    这里取最近更新的那个作为整个平台的兜底默认。
    """
    row = db.execute(
        text(_SELECT + " WHERE is_default = 1 ORDER BY updated_at DESC, created_at DESC LIMIT 1")
    ).first()
    return _row_to_dict(row) if row else None


def resolve_for_chat(db: Session, model_id: str) -> dict | None:
    """给对话链路取模型配置

    - 传了 model_id → 取那一条（不存在抛 NotFound）
    - 没传 / 传空 → 取默认模型

    返回 None 表示「模型中心里没有可用模型」，
    调用方（chat 模块）据此回退到 backend/.env 的 AI_MODEL_* 配置。
    """
    if model_id:
        return get_model(db, model_id)
    return get_default_model(db)


def _has_other_default(db: Session, provider: str, exclude_id: str) -> bool:
    """该 provider 下是否还有别的默认模型（排除 exclude_id）"""
    row = db.execute(
        text("SELECT 1 FROM models WHERE provider = :p AND is_default = 1 AND id != :i LIMIT 1"),
        {"p": provider, "i": exclude_id},
    ).first()
    return row is not None


def create_model(db: Session, data: dict) -> dict:
    """新增模型配置"""
    name = (data.get("name") or "").strip()
    provider = _normalize_provider(data.get("provider"))
    model_code = (data.get("model_code") or "").strip()
    base_url = (data.get("base_url") or "").strip()
    api_key = (data.get("api_key") or "").strip()

    if not name:
        raise BizException("请输入模型名称")
    if not model_code:
        raise BizException("请输入模型代码")

    dup = db.execute(
        text("SELECT 1 FROM models WHERE name = :n LIMIT 1"), {"n": name}
    ).first()
    if dup:
        raise Conflict(f"模型名称「{name}」已存在")

    new_id = _gen_id()
    now = _now_ms()
    db.execute(
        text("""
            INSERT INTO models
                (id, name, provider, model_code, base_url, api_key, is_default, created_at, updated_at)
            VALUES
                (:id, :n, :p, :mc, :bu, :ak, 0, :ts, :ts)
        """),
        {
            "id": new_id, "n": name, "p": provider, "mc": model_code,
            "bu": base_url, "ak": api_key, "ts": now,
        },
    )
    db.commit()
    return get_model(db, new_id)


def update_model(db: Session, model_id: str, data: dict) -> dict:
    """编辑模型配置（api_key 传空 = 保持原值）"""
    current = get_model(db, model_id)

    sets: list[str] = []
    params: dict = {"id": model_id, "ts": _now_ms()}

    if "name" in data and data["name"] is not None:
        name = data["name"].strip()
        if not name:
            raise BizException("请输入模型名称")
        dup = db.execute(
            text("SELECT 1 FROM models WHERE name = :n AND id != :i LIMIT 1"),
            {"n": name, "i": model_id},
        ).first()
        if dup:
            raise Conflict(f"模型名称「{name}」已存在")
        sets.append("name = :n")
        params["n"] = name

    new_provider = current["provider"]
    provider_changed = False
    if "provider" in data and data["provider"] is not None:
        new_provider = _normalize_provider(data["provider"])
        provider_changed = new_provider != current["provider"]
        sets.append("provider = :p")
        params["p"] = new_provider

    if "model_code" in data and data["model_code"] is not None:
        model_code = data["model_code"].strip()
        if not model_code:
            raise BizException("请输入模型代码")
        sets.append("model_code = :mc")
        params["mc"] = model_code

    if "base_url" in data and data["base_url"] is not None:
        sets.append("base_url = :bu")
        params["bu"] = data["base_url"].strip()

    # Key：空 = 不改；等于当前脱敏串 = 用户没动，视为不改
    if "api_key" in data and data["api_key"] is not None:
        incoming = data["api_key"].strip()
        if incoming and incoming != mask_api_key(current.get("api_key")):
            sets.append("api_key = :ak")
            params["ak"] = incoming

    # 换了 provider：重算默认位（新 provider 已有默认则不抢占，否则接过来）
    if provider_changed:
        sets.append("is_default = :df")
        params["df"] = 0 if _has_other_default(db, new_provider, model_id) else int(current.get("is_default", 0))

    sets.append("updated_at = :ts")

    db.execute(text(f"UPDATE models SET {', '.join(sets)} WHERE id = :id"), params)
    db.commit()
    return get_model(db, model_id)


def delete_model(db: Session, model_id: str) -> None:
    """删除模型配置"""
    get_model(db, model_id)  # 不存在直接抛 NotFound
    db.execute(text("DELETE FROM models WHERE id = :i"), {"i": model_id})
    db.commit()


def set_default(db: Session, model_id: str) -> dict:
    """设为默认：同一 provider 下的其它记录自动取消默认（同一事务内完成）"""
    row = get_model(db, model_id)
    provider = row["provider"]
    now = _now_ms()
    try:
        db.execute(
            text("UPDATE models SET is_default = 0, updated_at = :ts WHERE provider = :p AND is_default = 1"),
            {"p": provider, "ts": now},
        )
        db.execute(
            text("UPDATE models SET is_default = 1, updated_at = :ts WHERE id = :i"),
            {"i": model_id, "ts": now},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return get_model(db, model_id)
