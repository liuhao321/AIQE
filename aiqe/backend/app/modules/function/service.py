"""function 模块业务逻辑

约定（AIQE_DYNAMIC_FUNCTION_META 格式）：
- 文件第 1 行：`# AIQE_DYNAMIC_FUNCTION_META {json}`
  json 字段：
    function_code      str
    function_type      str
    function_name      str
    description        str
    enabled            bool
    language           "python"
    params             [{key, name, value_type, required, default_value, description, test_value}]
    outputs            [{key, name, value_type, description}]
    code               str   用户实现 execute(**kwargs) 的函数体
    updated_at         int   毫秒

- 用户实现：
    def execute(**kwargs):
        <user code>
    平台在 execute() 之上包一层 run(env_ctx, params) 负责参数解析 + 默认值填充。

API 输出（前端约定）：
    {code, type, name, description, enabled, language,
     inputs:[{code, name, type, required, default, description, testValue}],
     outputs:[{code, name, type, description}],
     codeBody, updatedAt}
"""
from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess as _subprocess
import sys as _sys
import tempfile as _tempfile
import time
from pathlib import Path
from typing import Optional

import yaml

from app.core.exceptions import BizException, Conflict, NotFound
from app.modules.function import _func_paths as paths
from app.modules.function.schemas import (
    FunctionOut,
    OutputItem,
    ParamItem,
    TypeItem,
)


# ---------- 路径兼容：DB 中项目路径可能存在编码 mojibake ----------
# 现象 1：DB 返回 "D:\\Code\\AIQECourse\\Phase1\\API项目-读书\\udc8b"，
#        真实磁盘是 "D:\\Code\\AIQECourse\\Phase1\\API项目-读书屋"。
# 现象 2：DB 中存在 surrogate 字符（如 \udc8b），已经无法精确还原。
# 现象 3：存在两个"同形"目录（一个正确编码，一个 mojibake），
#        os.path.exists 对两者都返回 True，但只有正确编码的目录有真实文件。
# 策略（按顺序尝试）：
#   1) 路径含 surrogate → 视为脏数据，跳到策略 2
#   2) 父目录存在 → 在父目录下扫所有子目录，挑"无 surrogate + CJK 字符最匹配"的那一个
#   3) 原值存在且无 surrogate → 直接用
#   4) 用 latin1→其他编码重新解码路径段 → 存在 → 用
#   5) 仍找不到 → 返回原值（业务方会自然 0 数据）
_CJK_TEST_ENCS = ("utf-8", "gbk", "gb18030", "big5", "shift_jis")


def _has_surrogate(s: str) -> bool:
    return any(0xD800 <= ord(c) <= 0xDFFF for c in s)


def _cjk_count(s: str) -> int:
    return sum(1 for c in s if "一" <= c <= "鿿")


def _resolve_workspace_path(workspace_path: str) -> str:
    """返回真实可用的目录路径。"""
    if not workspace_path:
        return workspace_path
    p = Path(workspace_path)

    # 策略 1：含 surrogate → 跳到策略 2
    if _has_surrogate(workspace_path):
        pass
    elif p.exists():
        # 不含 surrogate 且原值就存在
        return str(p)

    # 策略 2：在父目录下扫所有"无 surrogate + 名称最像 + CJK 字符最多"的那一个
    try:
        parent = p.parent
        if parent.exists() and parent.is_dir():
            target_bytes = p.name.encode("latin1", errors="ignore")
            # 取目标前 N 字节作为"前缀指纹"（surrogate 通常出现在路径末尾的 1-3 字节）
            prefix = target_bytes[:max(4, len(target_bytes) - 3)]
            best: tuple[int, str] | None = None  # (cjk_score, full_path)
            for entry in parent.iterdir():
                if not entry.is_dir():
                    continue
                if _has_surrogate(entry.name):
                    continue
                try:
                    cand_bytes = entry.name.encode("utf-8", errors="ignore")
                except Exception:
                    continue
                # 必须共享前 N 字节（避免误选 SKILL 这种前缀不同的）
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

# ---------- 预置类型 ----------
# 类型 = 一个方向（与「技能/提示词一个方向」原则一致）：
#   时间与标识：产出时间戳、唯一标识这类参数
#   会话与状态：产出可跨步骤复用的会话/状态句柄
PRESET_TYPES: list[str] = ["时间与标识", "会话与状态"]

# ---------- 禁用的危险关键字（保存前基础校验）----------
_FORBIDDEN_PATTERNS: list[tuple[str, str]] = [
    (r"\bos\.system\b", "禁止调用 os.system"),
    (r"\bsubprocess\b", "禁止使用 subprocess"),
    (r"\beval\s*\(", "禁止使用 eval"),
    (r"\bexec\s*\(", "禁止使用 exec"),
    (r"\b__import__\s*\(", "禁止使用 __import__"),
    (r"\bopen\s*\([^)]*['\"]w['\"]", "禁止以写入模式打开文件"),
    (r"\bcompile\s*\(", "禁止使用 compile"),
]

_TEST_TIMEOUT_SEC = 5


# ---------- 工具 ----------
def _now_ms() -> int:
    return int(time.time() * 1000)


def _read_py_meta(path: Path) -> dict | None:
    """读 .py 文件：第 1 行 = META 注释（JSON），其余行 = 用户代码体（自动填入 meta['code']）"""
    if not path.exists():
        return None
    try:
        with path.open("r", encoding="utf-8") as f:
            content = f.read()
    except Exception:
        return None
    lines = content.splitlines()
    if not lines:
        return None
    first = lines[0].strip()
    if not first.startswith(paths.META_PREFIX):
        return None
    payload = first[len(paths.META_PREFIX):].strip()
    try:
        meta = json.loads(payload)
    except Exception:
        return None
    if not isinstance(meta, dict):
        return None
    # 其余行作为代码体；若 META 里没有 code 字段，就自动从 .py 文件的剩余部分提取
    body = "\n".join(lines[1:]).strip("\n")
    # 已有 code 字段的优先用 meta 里的；否则用文件实际内容
    if not meta.get("code") and body:
        meta["code"] = body
    return meta


def _coerce_value(raw, target_type: str):
    if target_type == "string":
        return "" if raw is None else str(raw)
    if target_type in ("number", "float", "int"):
        try:
            f = float(raw)
            if target_type == "int":
                return int(f)
            return f
        except (TypeError, ValueError):
            return raw
    if target_type == "boolean":
        if isinstance(raw, bool):
            return raw
        return str(raw).strip().lower() in ("1", "true", "yes", "y", "on")
    if target_type in ("object", "array"):
        if isinstance(raw, (dict, list)):
            return raw
        if isinstance(raw, str):
            try:
                return json.loads(raw)
            except (TypeError, ValueError):
                return raw
        return raw
    if target_type in ("any",):
        return raw
    return raw


def _coerce_inputs(params: dict, inputs: list[dict]) -> dict:
    """按 inputs.value_type 把 params 里的字符串值转成目标类型"""
    out: dict = {}
    for it in inputs:
        k = it.get("key")
        if not k:
            continue
        v = params.get(k)
        if v is None:
            v = it.get("default_value", "")
        if isinstance(v, str) and v == "" and not it.get("required", True):
            v = it.get("default_value", "")
        out[k] = _coerce_value(v, it.get("value_type", "string"))
    return out


def _validate_code_safety(code: str) -> None:
    """保存前的"基础安全 + 语法"校验"""
    if code is None:
        raise BizException("代码体不能为空")
    try:
        ast.parse(code)
    except SyntaxError as e:
        raise BizException(f"代码语法错误：第 {e.lineno} 行 {e.msg or ''}".rstrip()) from None
    for pattern, hint in _FORBIDDEN_PATTERNS:
        if re.search(pattern, code):
            raise BizException(f"代码体非法：{hint}")


# ---------- API 字段 <-> 文件 meta 映射 ----------
def _api_type_to_value_type(t: str) -> str:
    """API 字段 type -> 文件 value_type 字段名（兼容）"""
    mapping = {
        "string": "string",
        "number": "float",
        "boolean": "boolean",
        "object": "object",
        "array": "array",
        "int": "int",
        "float": "float",
        "any": "any",
    }
    return mapping.get(t, "string")


def _value_type_to_api_type(t: str) -> str:
    """文件 value_type -> API 字段 type"""
    t = (t or "string").lower()
    if t in ("int", "float", "number"):
        return "number"
    if t in ("bool", "boolean"):
        return "boolean"
    if t == "object":
        return "object"
    if t == "array":
        return "array"
    if t == "any":
        return "any"
    return "string"


def _meta_to_function_out(type_name: str, code: str, meta: dict) -> dict:
    """meta dict -> API FunctionOut dict"""
    params: list[dict] = []
    for p in (meta.get("params") or []):
        params.append({
            "code": p.get("key", ""),
            "name": p.get("name", ""),
            "type": _value_type_to_api_type(p.get("value_type", "string")),
            "required": bool(p.get("required", True)),
            "default": p.get("default_value", None),
            "description": p.get("description", "") or "",
            "testValue": p.get("test_value", None),
            "valueSource": p.get("value_source", "const"),
            "valueRef": p.get("value_ref", None),
        })
    outputs: list[dict] = []
    for o in (meta.get("outputs") or []):
        outputs.append({
            "code": o.get("key", ""),
            "name": o.get("name", ""),
            "type": _value_type_to_api_type(o.get("value_type", "string")),
            "description": o.get("description", "") or "",
        })
    return {
        "code": code,
        "type": type_name,
        "name": meta.get("function_name", code),
        "description": meta.get("description", "") or "",
        "enabled": bool(meta.get("enabled", True)),
        "language": str(meta.get("language", "python")),
        "inputs": params,
        "outputs": outputs,
        "codeBody": str(meta.get("code", "")),
        "updatedAt": int(meta.get("updated_at", 0)),
    }


def _build_meta_from_api(
    type_name: str,
    code: str,
    name: str,
    description: str,
    enabled: bool,
    language: str,
    inputs: list[ParamItem],
    outputs: list[OutputItem],
    code_body: str,
) -> dict:
    """API 字段 -> 文件 meta dict"""
    return {
        "function_code": code,
        "function_type": type_name,
        "function_name": name,
        "description": description or "",
        "enabled": bool(enabled),
        "language": language,
        "params": [
            {
                "key": p.code,
                "name": p.name or "",
                "value_type": _api_type_to_value_type(p.type),
                "required": bool(p.required),
                "default_value": p.default if p.default is not None else "",
                "description": p.description or "",
                "test_value": p.testValue if p.testValue is not None else "",
                "value_source": p.valueSource or "const",
                "value_ref": p.valueRef if p.valueRef else "",
            }
            for p in inputs
        ],
        "outputs": [
            {
                "key": o.code,
                "name": o.name or "",
                "value_type": _api_type_to_value_type(o.type),
                "description": o.description or "",
            }
            for o in outputs
        ],
        "code": code_body or "",
        "updated_at": _now_ms(),
    }


def _build_py_source(meta: dict) -> str:
    """生成 .py 文件内容：第一行 = META 注释，下面 = execute(**kwargs) 实现

    meta["code"] 兼容两种写法：
    - 完整源码（自带顶层 def execute / __main__ 块）→ 原样作为正文，不再包骨架
    - 纯函数体片段（旧数据）→ 缩进后包进 def execute(**kwargs): 骨架
    """
    import json as _json
    header = f"{paths.META_PREFIX} {_json.dumps(meta, ensure_ascii=False)}"
    body = (meta.get("code", "") or "").replace("\r\n", "\n")
    if body.lstrip().startswith("def execute(") or body.lstrip().startswith("import ") \
            or body.lstrip().startswith("from "):
        # 完整源码：原样写入
        return f"{header}\n\n{body.lstrip()}\n"
    # 纯片段：缩进 execute 函数体
    user_lines = body.split("\n")
    if user_lines and user_lines[0].strip() == "":
        user_lines = user_lines[1:]
    indented = "\n".join(("    " + ln) if ln.strip() else ln for ln in user_lines)
    if not indented.strip():
        indented = "    return {}"
    return (
        f"{header}\n"
        f"\n"
        f"def execute(**kwargs):\n"
        f'    """用户实现：通过 kwargs[key] 读取每个 param 的值"""\n'
        f"{indented}\n"
    )


def _write_py(workspace_path: str, type_name: str, code: str, meta: dict) -> None:
    """写 .py 文件（仅一个文件，含 META 头 + execute 实现）"""
    py_file = paths.py_path(workspace_path, type_name, code)
    py_file.parent.mkdir(parents=True, exist_ok=True)
    src = _build_py_source(meta)
    tmp = py_file.with_suffix(py_file.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        f.write(src)
    tmp.replace(py_file)


# ---------- 预置类型初始化 ----------
def ensure_preset_types(workspace_path: str) -> None:
    """首次进入时确保预置类型目录存在"""
    for t in PRESET_TYPES:
        paths.type_dir(workspace_path, t)


# ---------- 类型 ----------
def list_types(workspace_path: str) -> list[dict]:
    workspace_path = _resolve_workspace_path(workspace_path)
    ensure_preset_types(workspace_path)
    items: list[dict] = []
    for t in paths.list_types(workspace_path):
        codes = paths.list_codes(workspace_path, t)
        items.append(TypeItem(
            name=t,
            count=len(codes),
            isPreset=t in PRESET_TYPES,
        ).model_dump())
    return items


def create_type(workspace_path: str, name: str) -> list[dict]:
    workspace_path = _resolve_workspace_path(workspace_path)
    ensure_preset_types(workspace_path)
    name = (name or "").strip()
    if not name:
        raise BizException("类型名称不能为空")
    if not paths.is_valid_type_name(name):
        raise BizException("类型名称仅允许英文/数字/下划线/中文")
    if name in paths.list_types(workspace_path):
        raise Conflict(f"类型 '{name}' 已存在")
    paths.type_dir(workspace_path, name)
    return list_types(workspace_path)


def rename_type(workspace_path: str, old: str, new: str) -> list[dict]:
    workspace_path = _resolve_workspace_path(workspace_path)
    ensure_preset_types(workspace_path)
    new = (new or "").strip()
    if not new:
        raise BizException("新名称不能为空")
    if not paths.is_valid_type_name(new):
        raise BizException("类型名称仅允许英文/数字/下划线/中文")
    if old not in paths.list_types(workspace_path):
        raise NotFound(f"类型 '{old}' 不存在")
    new_dir = paths.func_root(workspace_path) / new
    if new != old and new_dir.exists():
        raise Conflict(f"类型 '{new}' 已存在")
    old_dir = paths.type_dir(workspace_path, old)
    if not old_dir.exists():
        raise NotFound(f"类型 '{old}' 不存在")
    if new != old:
        old_dir.parent.mkdir(parents=True, exist_ok=True)
        old_dir.rename(new_dir)
    return list_types(workspace_path)


def delete_type(workspace_path: str, name: str) -> list[dict]:
    workspace_path = _resolve_workspace_path(workspace_path)
    ensure_preset_types(workspace_path)
    if name not in paths.list_types(workspace_path):
        raise NotFound(f"类型 '{name}' 不存在")
    if name in PRESET_TYPES:
        raise BizException("预置类型不能删除")
    shutil.rmtree(paths.type_dir(workspace_path, name), ignore_errors=True)
    return list_types(workspace_path)


# ---------- 函数 ----------
def list_functions(
    workspace_path: str,
    type_filter: Optional[str] = None,
    keyword: Optional[str] = None,
    include_disabled: bool = True,
) -> list[dict]:
    workspace_path = _resolve_workspace_path(workspace_path)
    ensure_preset_types(workspace_path)
    types = paths.list_types(workspace_path)
    items: list[dict] = []
    for t in types:
        if type_filter and t != type_filter:
            continue
        for code in paths.list_codes(workspace_path, t):
            meta = _read_py_meta(paths.py_path(workspace_path, t, code))
            if not meta:
                continue
            enabled = bool(meta.get("enabled", True))
            if not include_disabled and not enabled:
                continue
            out = _meta_to_function_out(t, code, meta)
            if keyword:
                k = keyword.lower()
                hay = " ".join([
                    out["code"], out["name"], out["type"], out["description"],
                ]).lower()
                if k not in hay:
                    continue
            items.append(out)
    items.sort(key=lambda x: (-x["updatedAt"], x["code"]))
    return items


def get_function(workspace_path: str, type_name: str, code: str) -> dict:
    workspace_path = _resolve_workspace_path(workspace_path)
    ensure_preset_types(workspace_path)
    if type_name not in paths.list_types(workspace_path):
        raise NotFound(f"类型 '{type_name}' 不存在")
    meta = _read_py_meta(paths.py_path(workspace_path, type_name, code))
    if not meta:
        raise NotFound(f"函数 '{code}' 不存在")
    return _meta_to_function_out(type_name, code, meta)


def create_function(
    workspace_path: str,
    code: str,
    type_name: str,
    name: str,
    description: str,
    enabled: bool,
    language: str,
    inputs: list[ParamItem],
    outputs: list[OutputItem],
    code_body: str,
) -> dict:
    workspace_path = _resolve_workspace_path(workspace_path)
    ensure_preset_types(workspace_path)
    code = (code or "").strip()
    type_name = (type_name or "").strip()

    if not code:
        raise BizException("函数代码不能为空")
    if not paths.is_valid_func_code(code):
        raise BizException("函数代码仅允许英文/数字/下划线")
    if not type_name:
        raise BizException("函数类型不能为空")
    if not paths.is_valid_type_name(type_name):
        raise BizException("类型名称仅允许英文/数字/下划线/中文")

    if type_name not in paths.list_types(workspace_path):
        paths.type_dir(workspace_path, type_name)
    if code in paths.list_codes(workspace_path, type_name):
        raise Conflict(f"函数 '{code}' 在类型 '{type_name}' 下已存在")

    _validate_code_safety(code_body)

    meta = _build_meta_from_api(
        type_name, code, name, description, enabled, language,
        inputs, outputs, code_body,
    )
    _write_py(workspace_path, type_name, code, meta)
    return get_function(workspace_path, type_name, code)


def update_function(
    workspace_path: str,
    code: str,
    type_name: str,
    name: Optional[str] = None,
    description: Optional[str] = None,
    enabled: Optional[bool] = None,
    language: Optional[str] = None,
    new_type: Optional[str] = None,
    inputs: Optional[list[ParamItem]] = None,
    outputs: Optional[list[OutputItem]] = None,
    code_body: Optional[str] = None,
) -> dict:
    workspace_path = _resolve_workspace_path(workspace_path)
    ensure_preset_types(workspace_path)
    type_name = (type_name or "").strip()
    if type_name not in paths.list_types(workspace_path):
        raise NotFound(f"类型 '{type_name}' 不存在")
    py_file = paths.py_path(workspace_path, type_name, code)
    meta = _read_py_meta(py_file)
    if not meta:
        raise NotFound(f"函数 '{code}' 不存在")

    # 处理迁移到新类型
    moved_to: Optional[str] = None
    if new_type is not None and new_type.strip() and new_type != type_name:
        new_type_clean = new_type.strip()
        if not paths.is_valid_type_name(new_type_clean):
            raise BizException("类型名称仅允许英文/数字/下划线/中文")
        if new_type_clean not in paths.list_types(workspace_path):
            paths.type_dir(workspace_path, new_type_clean)
        if code in paths.list_codes(workspace_path, new_type_clean):
            raise Conflict(f"函数 '{code}' 在类型 '{new_type_clean}' 下已存在")
        moved_to = new_type_clean
        meta["function_type"] = new_type_clean

    if name is not None:
        meta["function_name"] = name
    if description is not None:
        meta["description"] = description
    if enabled is not None:
        meta["enabled"] = bool(enabled)
    if language is not None:
        meta["language"] = language
    if inputs is not None:
        meta["params"] = [
            {
                "key": p.code,
                "name": p.name or "",
                "value_type": _api_type_to_value_type(p.type),
                "required": bool(p.required),
                "default_value": p.default if p.default is not None else "",
                "description": p.description or "",
                "test_value": p.testValue if p.testValue is not None else "",
                "value_source": p.valueSource or "const",
                "value_ref": p.valueRef if p.valueRef else "",
            }
            for p in inputs
        ]
    if outputs is not None:
        meta["outputs"] = [
            {
                "key": o.code,
                "name": o.name or "",
                "value_type": _api_type_to_value_type(o.type),
                "description": o.description or "",
            }
            for o in outputs
        ]
    if code_body is not None:
        _validate_code_safety(code_body)
        meta["code"] = code_body

    meta["updated_at"] = _now_ms()

    if moved_to:
        _write_py(workspace_path, moved_to, code, meta)
        # 删除旧位置的 .py
        if py_file.exists():
            py_file.unlink()
        return get_function(workspace_path, moved_to, code)
    else:
        _write_py(workspace_path, type_name, code, meta)
        return get_function(workspace_path, type_name, code)


def delete_function(workspace_path: str, type_name: str, code: str) -> None:
    workspace_path = _resolve_workspace_path(workspace_path)
    ensure_preset_types(workspace_path)
    if type_name not in paths.list_types(workspace_path):
        raise NotFound(f"类型 '{type_name}' 不存在")
    py_file = paths.py_path(workspace_path, type_name, code)
    if not py_file.exists():
        raise NotFound(f"函数 '{code}' 不存在")
    py_file.unlink()


def toggle_function(workspace_path: str, type_name: str, code: str) -> dict:
    workspace_path = _resolve_workspace_path(workspace_path)
    ensure_preset_types(workspace_path)
    if type_name not in paths.list_types(workspace_path):
        raise NotFound(f"类型 '{type_name}' 不存在")
    py_file = paths.py_path(workspace_path, type_name, code)
    meta = _read_py_meta(py_file)
    if not meta:
        raise NotFound(f"函数 '{code}' 不存在")
    meta["enabled"] = not bool(meta.get("enabled", True))
    meta["updated_at"] = _now_ms()
    _write_py(workspace_path, type_name, code, meta)
    return get_function(workspace_path, type_name, code)


# ---------- 执行（按项目维度，集成环境变量） ----------
# 模板占位符：{{VAR_NAME}} 或 {{ VAR_NAME }}（允许两侧空格）
# VAR_NAME 允许：英文/数字/下划线 + 中文（环境变量名经常是中文）
import re as _re

_PLACEHOLDER_RE = _re.compile(r"\{\{\s*([A-Za-z_一-鿿][A-Za-z0-9_一-鿿]*)\s*\}\}")


def _render_placeholders(value: str, env_vars: dict) -> str:
    """把 value 里的 {{VAR}} 替换成 env_vars[VAR]；找不到的占位符保留原样"""
    if not isinstance(value, str):
        return value
    def _repl(m: "_re.Match") -> str:
        var = m.group(1)
        if var in env_vars:
            return str(env_vars[var])
        return m.group(0)  # 保留 {{VAR}} 形式
    return _PLACEHOLDER_RE.sub(_repl, value)


def _render_params(params: dict, env_vars: dict) -> dict:
    """对入参 dict 中每个字符串值做 {{VAR}} 占位符替换"""
    out: dict = {}
    for k, v in (params or {}).items():
        if isinstance(v, str):
            out[k] = _render_placeholders(v, env_vars)
        else:
            out[k] = v
    return out


def _load_env_context(workspace_path: str, env_key: str | None) -> dict:
    """加载指定环境的全部变量为 {key: value} 字典"""
    from app.modules.env_var import service as env_var_service
    if not env_key:
        return {}
    items = env_var_service.list_env_vars(workspace_path, env_key)
    return {it["key"]: it.get("value", "") for it in items}


def _summarize_python_error(stderr: str) -> str:
    """从 Python traceback 提取最后一行作为可读错误信息"""
    if not stderr:
        return ""
    lines = [ln for ln in stderr.splitlines() if ln.strip()]
    if not lines:
        return ""
    for ln in reversed(lines):
        if "Error" in ln or "Exception" in ln:
            return ln.strip()
    return lines[-1].strip()


def execute_function(
    workspace_path: str,
    type_name: str,
    code: str,
    env_key: str | None = None,
    params: dict | str | None = None,
    inputs: list[dict] | None = None,
) -> dict:
    """按项目维度执行函数：把环境变量打包成 _context(JSON 字符串) + 参数传入。

    返回 {ok, result, stdout, stderr, error, envKey, envVars, timedOut}
    """
    workspace_path = _resolve_workspace_path(workspace_path)
    ensure_preset_types(workspace_path)
    if type_name not in paths.list_types(workspace_path):
        raise NotFound(f"类型 '{type_name}' 不存在")
    py_file = paths.py_path(workspace_path, type_name, code)
    if not py_file.exists():
        raise NotFound(f"函数 '{code}' 的代码文件不存在")
    meta = _read_py_meta(py_file)
    if not meta:
        raise NotFound(f"函数 '{code}' 的 META 头缺失")
    if not bool(meta.get("enabled", True)):
        raise BizException(f"函数 '{code}' 已禁用，请先启用后再执行")

    # 1) 加载环境变量
    env_vars = _load_env_context(workspace_path, env_key)
    # env_vars 里如果包含 _context-stdin 的特殊字段，这里不处理
    context_str = json.dumps(env_vars, ensure_ascii=False)

    # 2) 解析并按 inputs.value_type 强制转换
    if isinstance(params, str):
        try:
            params = json.loads(params)
        except (TypeError, ValueError):
            params = {}
    if not isinstance(params, dict):
        params = {}

    # 2.1) 用 inputs 数组的 valueSource/valueRef 拼出实际入参
    #     - valueSource=const：用 testValue（或 default）
    #     - valueSource=env：用 {{valueRef}} 作为占位符
    inputs_meta = meta.get("params") or []
    if inputs and isinstance(inputs, list) and inputs_meta:
        for it in inputs:
            # 兼容：客户端可能用 code 或 key；用 camelCase 字段（API 约定）
            k = it.get("code") or it.get("key")
            if not k:
                continue
            src = (it.get("valueSource") or it.get("value_source") or "const")
            if src == "env":
                ref = (it.get("valueRef") or it.get("value_ref") or "").strip()
                if ref:
                    params[k] = "{{" + ref + "}}"
            else:
                tv = it.get("testValue")
                if tv is None or tv == "":
                    tv = it.get("defaultValue") or it.get("default_value") or ""
                if tv != "" or k not in params:
                    params[k] = tv

    coerced = _coerce_inputs(params, inputs_meta or [])

    # 2.5) 渲染 {{VAR}} 占位符（用 env_vars 替换）
    rendered = _render_params(coerced, env_vars)

    # 2.6) 把渲染后的输入参数合并进 _context（让函数既能从 kwargs 里直接拿到，
    #      也可以通过 _context["phone"] 这种方式拿到）
    merged_context = dict(env_vars)
    for k, v in rendered.items():
        merged_context[k] = v
    context_str = json.dumps(merged_context, ensure_ascii=False)

    # 3) 组装 kwargs：_context 放第一位，再展开入参
    kwargs: dict = {"_context": context_str, **rendered}

    # 4) driver
    driver_src = (
        "import json, sys\n"
        f"sys.path.insert(0, {str(py_file.parent)!r})\n"
        f"mod = __import__('{code}')\n"
        "kwargs = json.loads(sys.argv[1])\n"
        "result = mod.execute(**kwargs)\n"
        "if result is None:\n"
        "    print('警告: execute() 返回 None（函数没有 return 或返回空），请检查代码体', file=sys.stderr)\n"
        "print(json.dumps(result, ensure_ascii=False, default=str))\n"
    )

    tmp_dir = _tempfile.mkdtemp(prefix="aiqe_func_exec_")
    try:
        driver_path = Path(tmp_dir) / "driver.py"
        driver_path.write_text(driver_src, encoding="utf-8")

        proc = _subprocess.run(
            [_sys.executable, str(driver_path), json.dumps(kwargs, ensure_ascii=False)],
            cwd=tmp_dir,
            capture_output=True,
            text=True,
            timeout=_TEST_TIMEOUT_SEC,
            env={"PATH": "", "SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", "")},
        )

        stdout = proc.stdout or ""
        stderr = proc.stderr or ""

        if proc.returncode != 0:
            return {
                "ok": False,
                "result": None,
                "stdout": stdout,
                "stderr": stderr,
                "error": _summarize_python_error(stderr) or f"进程退出码 {proc.returncode}",
                "envKey": env_key,
                "envVars": env_vars,
                "timedOut": False,
            }

        last_line = stdout.strip().splitlines()[-1] if stdout.strip() else ""
        try:
            result_obj = json.loads(last_line) if last_line else None
        except (TypeError, ValueError):
            result_obj = last_line

        return {
            "ok": True,
            "result": result_obj,
            "stdout": stdout,
            "stderr": stderr,
            "error": None,
            "envKey": env_key,
            "envVars": env_vars,
            "renderedParams": rendered,
            "timedOut": False,
        }
    except _subprocess.TimeoutExpired as e:
        return {
            "ok": False,
            "result": None,
            "stdout": (e.stdout or "") if isinstance(e.stdout, str) else "",
            "stderr": (e.stderr or "") if isinstance(e.stderr, str) else "",
            "error": f"执行超时（>{_TEST_TIMEOUT_SEC}s）",
            "envKey": env_key,
            "envVars": env_vars,
            "renderedParams": rendered,
            "timedOut": True,
        }
    except Exception as e:  # noqa: BLE001
        return {
            "ok": False,
            "result": None,
            "stdout": "",
            "stderr": "",
            "error": f"{type(e).__name__}: {e}",
            "envKey": env_key,
            "envVars": env_vars,
            "renderedParams": rendered,
            "timedOut": False,
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


# ---------- 测试执行 ----------
def test_function(
    workspace_path: str,
    type_name: str,
    code: str,
    env_ctx: dict | str | None,
    params: dict | str | None,
    inputs: list[dict] | None = None,
) -> dict:
    """在子进程里执行 .py 文件的 execute(**kwargs)，返回执行结果"""
    workspace_path = _resolve_workspace_path(workspace_path)
    ensure_preset_types(workspace_path)
    if type_name not in paths.list_types(workspace_path):
        raise NotFound(f"类型 '{type_name}' 不存在")
    py_file = paths.py_path(workspace_path, type_name, code)
    if not py_file.exists():
        raise NotFound(f"函数 '{code}' 的代码文件不存在")
    meta = _read_py_meta(py_file)
    if not meta:
        raise NotFound(f"函数 '{code}' 的 META 头缺失")

    # 解析 params
    if isinstance(params, str):
        try:
            params = json.loads(params)
        except (TypeError, ValueError):
            params = {}
    if not isinstance(params, dict):
        params = {}
    coerced = _coerce_inputs(params, meta.get("params") or [])

    # driver：导入用户模块 + 调用 execute(**coerced)
    driver_src = (
        "import json, sys\n"
        f"sys.path.insert(0, {str(py_file.parent)!r})\n"
        f"mod = __import__('{code}')\n"
        "params = json.loads(sys.argv[1])\n"
        "result = mod.execute(**params)\n"
        "print(json.dumps(result, ensure_ascii=False, default=str))\n"
    )

    tmp_dir = _tempfile.mkdtemp(prefix="aiqe_func_test_")
    try:
        driver_path = Path(tmp_dir) / "driver.py"
        driver_path.write_text(driver_src, encoding="utf-8")

        proc = _subprocess.run(
            [_sys.executable, str(driver_path), json.dumps(coerced, ensure_ascii=False)],
            cwd=tmp_dir,
            capture_output=True,
            text=True,
            timeout=_TEST_TIMEOUT_SEC,
            env={"PATH": "", "SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", "")},
        )

        stdout = proc.stdout or ""
        stderr = proc.stderr or ""

        if proc.returncode != 0:
            return {
                "ok": False,
                "result": None,
                "stdout": stdout,
                "stderr": stderr,
                "error": f"进程退出码 {proc.returncode}",
                "timedOut": False,
            }

        last_line = stdout.strip().splitlines()[-1] if stdout.strip() else ""
        try:
            result_obj = json.loads(last_line) if last_line else None
        except (TypeError, ValueError):
            result_obj = last_line

        return {
            "ok": True,
            "result": result_obj,
            "stdout": stdout,
            "stderr": stderr,
            "error": None,
            "timedOut": False,
        }
    except _subprocess.TimeoutExpired as e:
        return {
            "ok": False,
            "result": None,
            "stdout": (e.stdout or "") if isinstance(e.stdout, str) else "",
            "stderr": (e.stderr or "") if isinstance(e.stderr, str) else "",
            "error": f"执行超时（>{_TEST_TIMEOUT_SEC}s）",
            "timedOut": True,
        }
    except Exception as e:  # noqa: BLE001
        return {
            "ok": False,
            "result": None,
            "stdout": "",
            "stderr": "",
            "error": f"{type(e).__name__}: {e}",
            "timedOut": False,
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
