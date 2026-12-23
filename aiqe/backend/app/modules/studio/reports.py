"""Export immutable run summaries without inputs, screenshots or response content."""
from pathlib import Path
import uuid
from app.core.exceptions import BizException
from app.modules.artifact_center import service as artifacts
from . import assets, runs


def report(item):
    keys = (
        "id",
        "parent",
        "title",
        "scenario",
        "revision",
        "point",
        "environment",
        "runner",
        "label",
        "build",
        "actor",
        "created",
        "updated",
        "state",
        "total",
        "passed",
        "failed",
    )
    result = {key: item[key] for key in keys}
    if item["scenario"]:
        result["attempts"] = [
            {
                **group,
                "steps": [
                    {
                        k: v
                        for k, v in step.items()
                        if k in ("index", "action", "ok", "elapsed", "status", "rowCount")
                    }
                    for step in group["steps"]
                ],
            }
            for group in item["result"]
        ]
    else:
        result["cases"] = [
            {k: v for k, v in entry.items() if k in ("caseId", "actor", "time", "state")}
            for entry in item["result"].values()
        ]
    return result


def archive(c, rid, upload):
    if upload:
        c.manage()
    item = runs.read(c.db, c.pid, rid)
    if item["state"] not in ("passed", "failed", "cancelled"):
        raise BizException("请在本轮完成后归档")
    root = Path(c.ws).resolve()
    folder = root / "AI-执行资产" / "reports"
    if not folder.resolve().is_relative_to(root):
        raise BizException("报告目录不可用")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (item["id"] + "-" + uuid.uuid4().hex[:10] + ".json")
    with path.open("x", encoding="utf-8") as f:
        f.write(assets.dump(report(item)))
    rel = path.relative_to(root).as_posix()
    assets.event(c.db, c.pid, c.user, "归档执行报告", rel)
    c.db.commit()
    if upload:
        try:
            artifact = artifacts.upload_artifact(c.db, c.pid, c.ws, rel)
        except (BizException, OSError):
            return {"path": rel, "uploaded": False}
        assets.event(c.db, c.pid, c.user, "报告上传对象存储", artifact["id"])
        c.db.commit()
        return {"path": rel, "uploaded": True}
    return {"path": rel}
