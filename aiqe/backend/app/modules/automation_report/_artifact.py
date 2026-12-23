"""automation_report 模块：报告产物上传到对象存储（MinIO）

**为什么放在业务模块里**：产物归属 automation_report 业务 —— 哪些文件算"交付物"、
对象名怎么拼、失败怎么降级，都由本模块自己决定；平台级基础设施客户端
（app/common/infra.py）只提供"上传 / 取预签名链接"两个原子能力。

约定：
- 一次执行的交付物（<workspace>/AI-自动化测试报告/<plan_id>/<exec_id>/ 下）：
  1. allure-report/**       Allure 静态报告（index.html + 资源）
  2. allure-results/*.json  用例结果 JSON
  3. environment.properties 执行环境快照
- 对象名：<projectId>/<产物相对工作空间的路径>（统一用 / 分隔）
  例：p261214201056533/AI-自动化测试报告/plan-A/20260101-100000/allure-report/index.html
- 上传记录（本地 JSON：每个文件已传的对象名 + 大小 + mtime）：
  <workspace>/.aiqe/artifacts/<plan_id>/<exec_id>.json
  报告本身不入库，产物元数据跟着磁盘走；链接不落库（预签名链接有有效期）。
- 本地副本保留：工作空间里的报告目录是 AI 要读的文件，上传不删本地。
- 降级：MinIO 不可用 / 上传失败 → 不给链接，接口照常 200，报告照常生成。
- 链接有效期：LINK_TTL_SECONDS 秒，接口返回时现算。
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any

from app.common import infra

logger = logging.getLogger("app.modules.automation_report")

# 预签名下载链接有效期（秒）
LINK_TTL_SECONDS = 3600

# 上传记录目录（工作空间内的平台约定目录，与 .aiqe/skills、.aiqe/mcp 同级）
_RECORD_ROOT = Path(".aiqe") / "artifacts"

# 主交付物（相对执行目录）优先级
_PRIMARY_REL = "allure-report/index.html"


def _now_ms() -> int:
    return int(time.time() * 1000)


def _record_file(workspace_path: str, plan_id: str, exec_id: str) -> Path:
    """上传记录文件路径：<workspace>/.aiqe/artifacts/<plan_id>/<exec_id>.json"""
    return Path(workspace_path) / _RECORD_ROOT / plan_id / f"{exec_id}.json"


def object_name_for(project_id: str, rel_path: str) -> str:
    """对象名 = <projectId>/<产物相对工作空间的路径>（统一 / 分隔）"""
    pid = (project_id or "").strip().replace("\\", "/")
    rel = (rel_path or "").replace("\\", "/").lstrip("/")
    if not pid or not rel:
        return ""
    return f"{pid}/{rel}"


def _rel_to_workspace(workspace_path: str, file_path: Path) -> str:
    """产物相对工作空间的路径（posix）；越界时退化为文件名"""
    try:
        return file_path.relative_to(Path(workspace_path)).as_posix()
    except ValueError:
        return file_path.name


def collect_artifacts(exec_path: Path) -> list[Path]:
    """列出一次执行的交付物文件（Allure 报告 / 结果 JSON / 环境快照）"""
    files: list[Path] = []
    report_dir = exec_path / "allure-report"
    if report_dir.is_dir():
        files.extend(sorted(p for p in report_dir.rglob("*") if p.is_file()))
    results_dir = exec_path / "allure-results"
    if results_dir.is_dir():
        files.extend(sorted(p for p in results_dir.glob("*.json") if p.is_file()))
    env_file = exec_path / "environment.properties"
    if env_file.is_file():
        files.append(env_file)
    return files


def _pick_primary(records: list[dict[str, Any]]) -> str:
    """挑主交付物：优先 allure-report/index.html，其次任意 html，最后第一个"""
    by_path = {r["path"]: r for r in records}
    if _PRIMARY_REL in by_path:
        return by_path[_PRIMARY_REL]["object"]
    for r in records:
        if r["path"].endswith(".html"):
            return r["object"]
    return records[0]["object"] if records else ""


def _read_record(path: Path) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_record(path: Path, data: dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        tmp.replace(path)
    except OSError as exc:
        logger.debug("[automation_report] 写上传记录失败：%s", exc)


def ensure_uploaded(workspace_path: str, project_id: str, plan_id: str, exec_path: Path) -> str:
    """确保本次执行的交付物已上传对象存储；返回主交付物对象名（失败返回空串）

    已上传且文件未变化（大小 + mtime 一致）的文件直接跳过，不重复传。
    """
    if not project_id:
        return ""
    files = collect_artifacts(exec_path)
    if not files:
        return ""

    exec_id = exec_path.name
    record_path = _record_file(workspace_path, plan_id, exec_id)
    old_files: dict[str, dict[str, Any]] = {}
    for item in _read_record(record_path).get("files", []) or []:
        if isinstance(item, dict) and item.get("path"):
            old_files[item["path"]] = item

    records: list[dict[str, Any]] = []
    for file_path in files:
        rel = _rel_to_workspace(workspace_path, file_path)
        try:
            stat = file_path.stat()
        except OSError:
            continue
        sig = f"{stat.st_size}:{int(stat.st_mtime)}"
        obj = object_name_for(project_id, rel)
        prev = old_files.get(rel)
        if prev and prev.get("sig") == sig and prev.get("object"):
            records.append(prev)
            continue
        uploaded = infra.upload_file(str(file_path), obj)
        if not uploaded:
            # MinIO 不可用 / 上传失败 → 降级：不写记录、不给链接，报告照常
            logger.info("[automation_report] 产物上传失败（降级：仅本地）：%s", rel)
            return ""
        records.append({
            "path": rel,
            "object": uploaded,
            "sig": sig,
            "size": stat.st_size,
        })

    primary = _pick_primary(records)
    _write_record(record_path, {
        "projectId": project_id,
        "planId": plan_id,
        "executionId": exec_id,
        "updatedAt": _now_ms(),
        "primaryObject": primary,
        "files": records,
    })
    return primary


def presigned_link(object_name: str) -> str:
    """产物下载链接（有效期 LINK_TTL_SECONDS；MinIO 不可用返回空串）"""
    if not object_name:
        return ""
    return infra.presigned_url(object_name, LINK_TTL_SECONDS)


def execution_artifact_info(
    workspace_path: str,
    project_id: str,
    plan_id: str,
    exec_path: Path,
) -> dict[str, str]:
    """产物信息 {artifactObject, downloadUrl}；上传失败 → 两个字段都是空串"""
    try:
        primary = ensure_uploaded(workspace_path, project_id, plan_id, exec_path)
    except Exception as exc:  # noqa: BLE001 - 产物上传任何异常都不该影响报告读取
        logger.warning("[automation_report] 产物上传异常（降级：仅本地）：%s", exc)
        return {"artifactObject": "", "downloadUrl": ""}
    return {"artifactObject": primary, "downloadUrl": presigned_link(primary)}
