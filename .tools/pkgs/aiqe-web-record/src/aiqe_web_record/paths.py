"""Pure path, batch-id, and payload helpers. No Playwright."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

BATCH_ID_PATTERN = re.compile(r"^\d{8}-\d{6}$")


def generate_batch_id(now: datetime | None = None) -> str:
    """Return batch id `YYYYMMDD-HHmmss`. Uses `now` if provided, else `datetime.now()`."""
    moment = now if now is not None else datetime.now()
    return moment.strftime("%Y%m%d-%H%M%S")


BATCH_ROOT_NAME = "web"
BATCH_CATEGORY = "AI-信息采集"
IMG_SUBDIR = "img"
JSON_SUBDIR = "json"
SCREENSHOT_PREFIX = "screenshot_"


def make_batch_dir(root: str | Path, batch_id: str) -> Path:
    """采集根目录：`<root>/AI-信息采集`

    目录按**语义**组织，不再套一层时间戳批次目录：
        AI-信息采集/<模块>/<功能点>/{img,json}/<NNN>.{png,json}
    例：AI-信息采集/报表/事件分类/img/screenshot_001.png

    batch_id 只作为一次采集会话的标识写进元数据，不再当目录名 ——
    用户要的是「一眼看懂的模块/功能点结构」，不是一堆时间戳。
    """
    batch_dir = Path(root).expanduser().resolve() / BATCH_CATEGORY
    batch_dir.mkdir(parents=True, exist_ok=True)
    return batch_dir


def next_seq(target_dir: str | Path) -> int:
    """Return next sequence number (1-based). Scans `<target_dir>/img/screenshot_*.png`.

    序号在**每个功能点目录内独立**：同一个功能点再采一次就接着 002 往下排，
    不覆盖之前的截图。
    """
    img_dir = Path(target_dir) / IMG_SUBDIR
    if not img_dir.is_dir():
        return 1
    max_n = 0
    for p in img_dir.glob(f"{SCREENSHOT_PREFIX}*.png"):
        stem = p.stem  # 'screenshot_007'
        suffix = stem[len(SCREENSHOT_PREFIX):]
        if suffix.isdigit():
            max_n = max(max_n, int(suffix))
    return max_n + 1


def build_dom_payload(html: str, img_relpath: str) -> dict[str, str]:
    """Build the `dom_NNN.json` payload. `img_relpath` is relative to the target dir."""
    return {"content": html, "img": img_relpath}


# ============================================================
# 会话信息文件（给 status / stop 用）
# ============================================================
SESSION_FILE_NAME = ".aiqe-web-record.session.json"


def session_file_path() -> Path:
    """会话信息文件路径（放用户主目录）"""
    return Path.home() / SESSION_FILE_NAME


def write_session_info(info: dict) -> Path:
    """写入当前会话信息（pid / 批次号 / 输出目录）"""
    p = session_file_path()
    p.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def read_session_info() -> dict | None:
    """读取会话信息；读不到或坏了 → None"""
    p = session_file_path()
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def clear_session_info() -> None:
    """删除会话信息文件（会话结束时调用）"""
    try:
        session_file_path().unlink()
    except OSError:
        pass
