"""Small filesystem version helper used by requirement and case assets."""
from hashlib import sha256
from pathlib import Path

def disk(path):
    path = Path(path)
    return path.read_bytes() if path.exists() else None

def digest(value):
    if value is None:
        return "missing"
    if isinstance(value, str):
        value = value.encode()
    return sha256(value).hexdigest()

def snapshots(workspace, folder):
    root = Path(workspace) / folder
    if not root.exists():
        return {}
    return {p.name: p.read_text(encoding="utf-8-sig") for p in root.glob("*") if p.is_file()}

def publish(path, content, expected="missing", before_export=None):
    path = Path(path)
    current = digest(disk(path))
    if expected not in (None, "missing") and current != expected:
        from app.core.exceptions import Conflict
        raise Conflict("文件已被其他人修改，请刷新后重试")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path
