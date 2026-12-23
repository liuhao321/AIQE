"""Copy legacy workspaces without changing the originals. Stop API/worker writes before --apply."""
import argparse
import hashlib
import shutil
import stat
import sys
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import settings
from app.db.session import SessionLocal
from app.modules.project.service import directory_name


def manifest(root):
    result = {}
    for path in [root, *root.rglob("*")]:
        if path.is_symlink() or getattr(path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"不迁移链接或联接目录 {path}")
        key = path.relative_to(root)
        if path.is_dir():
            result[key] = None
        else:
            with path.open("rb") as stream:
                result[key] = hashlib.file_digest(stream, "sha256").hexdigest()
    return result


def migrate(names, apply=False):
    old = (Path.home() / ".aiqe_data" / "workspace").resolve()
    new = settings.workspace_root_path
    if new == old or new.is_relative_to(old) or old.is_relative_to(new):
        raise ValueError("新旧目录必须独立")
    with SessionLocal() as db, db.begin():
        rows = db.execute(text("SELECT id,name,workspace_path,is_deleted FROM projects FOR UPDATE")).mappings().all()
        for name in names:
            directory_name(name)
            (project,) = [r for r in rows if r["name"] == name and not r["is_deleted"]]
            src, dest = old / name, new / name
            if project["workspace_path"] == name and dest.is_dir():
                print(name, "已迁移")
                continue
            if Path(project["workspace_path"]) != src or not src.is_dir():
                raise ValueError(f"{name} 并非旧版默认目录")
            for row in rows:
                if row["id"] != project["id"] and row["workspace_path"]:
                    other = (new / row["workspace_path"]).resolve()
                    if dest.is_relative_to(other) or other.is_relative_to(dest):
                        raise ValueError(f"{name} 目标已被占用")
            before = manifest(src)
            if apply and not dest.exists():
                shutil.copytree(src, dest, symlinks=True)
            if dest.exists() and (manifest(dest) != before or manifest(src) != before):
                raise ValueError(f"{name} 文件校验未通过，保留原配置")
            if apply:
                result = db.execute(text(
                    "UPDATE projects SET workspace_path=:name WHERE id=:id AND workspace_path=:old"
                ), {"name": name, "id": project["id"], "old": project["workspace_path"]})
                if result.rowcount != 1:
                    raise ValueError("项目路径已变化")
            print(name, len(before) - 1, "项", "已校验" if apply else "预检通过")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="+")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    migrate(args.names, args.apply)
