"""只读检查计划的编排引用和简单模板变量，不渲染模板或返回变量值。"""
import re
from pathlib import Path

import yaml

from app.modules.automation_flow._paths import DIR_NAME

_VARIABLE = re.compile(r"\{\{\s*([A-Z_][A-Z0-9_]*)\s*\}\}")


def _read(path: Path, root: Path) -> dict | None:
    try:
        if not path.resolve().is_relative_to(root) or not path.is_file():
            return None
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else None
    except (OSError, UnicodeError, ValueError, RuntimeError, yaml.YAMLError):
        return None


def _outputs(raw) -> set[str]:
    if isinstance(raw, dict):
        return set(raw)
    if isinstance(raw, list):
        return {x["name"] for x in raw if isinstance(x, dict) and isinstance(x.get("name"), str)}
    return set()


def check_plan(workspace: str, flows: list[dict]) -> dict:
    root = Path(workspace).resolve()
    required, unavailable = set(), []
    count = 0
    for ref in flows:
        filename = ref["sourceFlowFile"]
        flow = None
        if filename.endswith(".yaml") and not any(c in filename for c in "/\\:"):
            flow = _read(root / DIR_NAME / filename, root)
        groups = (flow or {}).get("case_flows")
        tasks = [t for g in (groups if isinstance(groups, list) else [])
                 if isinstance(g, dict) and isinstance(g.get("tasks"), list)
                 for t in g["tasks"] if isinstance(t, dict)]
        if not tasks:
            unavailable.append(ref.get("name") or ref["sourceFlowId"])
        count += len(tasks)
        produced = set()
        for t in tasks:
            for field in ("input", "detail"):
                required.update(set(_VARIABLE.findall(str(t.get(field) or ""))) - produced)
            produced.update(_outputs(t.get("output")))
    missing = {}
    envs = root / "AI-环境变量"
    if envs.is_dir() and envs.resolve().is_relative_to(root):
        for d in envs.iterdir():
            if not d.is_dir() or not (d / "meta.yaml").is_file():
                continue
            values = _read(d / "env_var.yaml", root) or {}
            missing[d.name] = sorted(k for k in required if values.get(k) in (None, ""))
    return {"taskCount": count, "unavailableFlows": unavailable,
            "references": sorted(required), "missingByEnv": missing}

