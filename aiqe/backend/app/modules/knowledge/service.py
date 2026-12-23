"""knowledge 模块业务逻辑：管理项目工作空间下的「AI-知识库」目录

目录约定：
<project.workspace_path>/AI-知识库/
  ├── <子目录>/
  │   └── <文档文件>
  └── <文档文件>

安全边界：所有相对路径都相对「AI-知识库」根解析（复用 workspace.service.safe_join），
所以既逃不出知识库根目录，也不可能写到工作空间其它位置。

对外能力：
- build_dir_tree()  左侧文件夹树（只含目录）
- list_entries()    右侧当前目录条目（目录 + 文件）
- mkdir()           新建文件夹
- upload_files()    上传文档
- delete_entry()    删除文件 / 空文件夹
"""
from __future__ import annotations

import locale
import time
from pathlib import Path
from typing import Any, Iterable

from app.core.exceptions import BizException
from app.modules.knowledge import artifacts
from app.modules.workspace.service import safe_join, validate_name

# 知识库根目录名（相对项目工作空间）
KB_ROOT = "AI-知识库"

# 上传单文件大小上限（字节）：超过则拒绝
MAX_UPLOAD_BYTES = 20 * 1024 * 1024

# 文件夹树最大递归深度（防御异常深的目录树）
MAX_TREE_DEPTH = 20


# ============================================================
# 路径工具
# ============================================================

def _now_ms() -> int:
    return int(time.time() * 1000)


def normalize_rel(rel_path: str | None) -> str:
    """统一用 / 分隔并去掉前后 /（空串 = 知识库根目录）"""
    return (rel_path or "").replace("\\", "/").strip("/")


def kb_root(workspace_path: str) -> Path:
    """知识库根目录：<项目工作空间>/AI-知识库（不存在则自动创建）"""
    p = Path(workspace_path) / KB_ROOT
    try:
        p.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise BizException(f"无法创建知识库目录「{KB_ROOT}」：{e}") from e
    return p.resolve()


def kb_safe_join(workspace_path: str, rel_path: str) -> Path:
    """把「知识库内相对路径」安全地解析为绝对路径

    - 拦截绝对路径、.. 穿越、越出知识库根目录
    - 目标不存在时也返回路径（新建场景需要）
    """
    return safe_join(str(kb_root(workspace_path)), normalize_rel(rel_path))


def _check_name(name: str) -> str:
    """校验新建 / 上传用的名称合法性，返回去空白后的名字"""
    validate_name(name)
    cleaned = name.strip()
    # validate_name 只挡了路径分隔符，Windows 上 "." / ".." 仍是非法目录名
    if cleaned in (".", ".."):
        raise BizException(f"名称「{cleaned}」不合法")
    # Windows 不允许结尾是空格或点
    if cleaned.endswith((" ", ".")):
        raise BizException(f"名称「{cleaned}」不合法：不能以空格或点结尾")
    return cleaned


# ============================================================
# 条目信息
# ============================================================

def _dir_info(p: Path, rel: str) -> dict[str, Any]:
    stat = p.stat()
    return {
        "name": p.name,
        "path": rel,
        "dirPath": _dir_path(rel),
        "type": "dir",
        "extension": "",
        "size": 0,
        "modifiedAt": int(stat.st_mtime * 1000),
    }


def _dir_path(rel: str) -> str:
    """相对路径的父目录（根目录返回空串）

    搜索结果要带「文件在哪个目录下」——前端列表按目录分组显示时要用。
    """
    norm = rel.replace("\\", "/")
    return norm.rsplit("/", 1)[0] if "/" in norm else ""


def _file_info(p: Path, rel: str, download_url: str = "") -> dict[str, Any]:
    stat = p.stat()
    ext = ""
    if "." in p.name:
        ext = p.name.rsplit(".", 1)[1].lower()
    return {
        "name": p.name,
        "path": rel,
        "dirPath": _dir_path(rel),
        "type": "file",
        "extension": ext,
        "size": stat.st_size,
        "modifiedAt": int(stat.st_mtime * 1000),
        # 对象存储下载链接（现算，会过期；没有对象 / 对象存储不可用时为空串）
        "downloadUrl": download_url,
    }


def _child_rel(parent_rel: str, name: str) -> str:
    return f"{parent_rel}/{name}" if parent_rel else name


def _download_url(
    workspace_path: str, rel: str, index: dict[str, Any] | None = None
) -> str:
    """按知识库内相对路径取现算的下载链接

    - 链接**不落库**：索引里只存对象名，链接每次现算（会过期）
    - 文件没上传过 / 对象存储不可用 → 空串（前端看到「暂无下载链接」）
    """
    idx = index if index is not None else artifacts.load_index(workspace_path)
    entry = (idx.get("files") or {}).get(rel)
    if not isinstance(entry, dict):
        return ""
    return artifacts.presign(str(entry.get("objectName") or ""))


# ============================================================
# 读取：文件夹树 / 当前目录条目
# ============================================================

def _scan_dirs(parent: Path, parent_rel: str, depth: int, counter: dict[str, int]) -> list[dict[str, Any]]:
    """递归扫描目录（**只含子文件夹**），隐藏项（. 开头）过滤

    counter 累加全库统计（文件夹数 / 文件数）
    """
    if depth >= MAX_TREE_DEPTH:
        return []
    try:
        entries = list(parent.iterdir())
    except OSError:
        return []

    dirs = [
        p for p in entries
        if p.is_dir() and not p.name.startswith(".")
    ]
    # 中文 collation 排序
    dirs.sort(key=lambda x: locale.strcoll(x.name.lower(), ""))

    out: list[dict[str, Any]] = []
    for d in dirs:
        rel = _child_rel(parent_rel, d.name)
        counter["dirs"] += 1
        out.append({
            "name": d.name,
            "path": rel,
            "type": "dir",
            "children": _scan_dirs(d, rel, depth + 1, counter),
        })

    # 统计本层的文件数（不返回文件本身，文件在右侧列表里看）
    counter["files"] += sum(
        1 for p in entries
        if p.is_file() and not p.name.startswith(".")
    )
    return out


def build_dir_tree(workspace_path: str) -> dict[str, Any]:
    """左侧文件夹树（只含目录，不含文件）

    返回：{
      "root": "<AI-知识库 绝对路径>",
      "nodes": [{name, path, type, children}],
      "totalDirs": 12,     # 全库文件夹数
      "totalFiles": 34,    # 全库文件数
    }
    """
    root = kb_root(workspace_path)
    counter = {"dirs": 0, "files": 0}
    nodes = _scan_dirs(root, "", 0, counter)
    return {
        "root": str(root),
        "nodes": nodes,
        "totalDirs": counter["dirs"],
        "totalFiles": counter["files"],
    }


def list_entries(workspace_path: str, rel_path: str) -> dict[str, Any]:
    """列出当前目录下的条目（目录在前、文件在后）

    返回：{root, path, dirs: [...], files: [...]}
    """
    target = kb_safe_join(workspace_path, rel_path)
    if not target.is_dir():
        raise BizException(f"目录不存在或不是文件夹：{normalize_rel(rel_path) or '/'}")

    rel = normalize_rel(rel_path)
    try:
        entries = list(target.iterdir())
    except OSError as e:
        raise BizException(f"无法读取目录「{rel or '/'}」：{e}") from e

    dirs: list[dict[str, Any]] = []
    files: list[dict[str, Any]] = []
    # 对象存储索引（只读一次，避免每个文件都去读盘）
    index = artifacts.load_index(workspace_path)
    for p in entries:
        if p.name.startswith("."):
            continue
        item_rel = _child_rel(rel, p.name)
        if p.is_dir():
            dirs.append(_dir_info(p, item_rel))
        elif p.is_file():
            files.append(
                _file_info(p, item_rel, _download_url(workspace_path, item_rel, index))
            )

    dirs.sort(key=lambda x: locale.strcoll(x["name"].lower(), ""))
    files.sort(key=lambda x: locale.strcoll(x["name"].lower(), ""))

    return {
        "root": str(kb_root(workspace_path)),
        "path": rel,
        "dirs": dirs,
        "files": files,
    }


# ============================================================
# 读取：全库搜索
# ============================================================

# 一次搜索最多返回多少条（防止响应被撑爆）
MAX_SEARCH_RESULTS = 200


def search_entries(workspace_path: str, keyword: str) -> dict[str, Any]:
    """全库搜索：名称含关键字的文件夹 + 文件（不区分大小写的包含匹配）

    返回：{keyword, dirs: [...], files: [...], total, truncated}
    条目结构和 list_entries 同构（name/path/type/extension/size/modifiedAt），
    path 是相对知识库根的路径，前端拿来直接跳转。
    """
    kw = (keyword or "").strip().lower()
    if not kw:
        return {"keyword": "", "dirs": [], "files": [], "total": 0, "truncated": False}

    root = kb_root(workspace_path)
    dirs: list[dict[str, Any]] = []
    files: list[dict[str, Any]] = []
    # 对象存储索引（只读一次）
    index = artifacts.load_index(workspace_path)

    def walk(parent: Path, parent_rel: str, depth: int) -> bool:
        """递归收集匹配项；返回 False 表示已收满，不再继续下钻"""
        if depth >= MAX_TREE_DEPTH:
            return True
        try:
            entries = list(parent.iterdir())
        except OSError:
            return True

        # 同层先收本层（文件夹在前），浅层结果排前面；隐藏项（. 开头）跳过
        sub_dirs: list[tuple[Path, str]] = []
        for p in entries:
            if p.name.startswith("."):
                continue
            rel = _child_rel(parent_rel, p.name)
            if p.is_dir():
                sub_dirs.append((p, rel))
            elif p.is_file() and kw in p.name.lower():
                files.append(
                    _file_info(p, rel, _download_url(workspace_path, rel, index))
                )

        sub_dirs.sort(key=lambda x: locale.strcoll(x[0].name.lower(), ""))
        for p, rel in sub_dirs:
            if kw in p.name.lower():
                dirs.append(_dir_info(p, rel))

        if len(dirs) + len(files) >= MAX_SEARCH_RESULTS:
            return False
        for p, rel in sub_dirs:
            if not walk(p, rel, depth + 1):
                return False
        return True

    walk(root, "", 0)
    total = len(dirs) + len(files)
    return {
        "keyword": kw,
        "dirs": dirs,
        "files": files,
        "total": total,
        "truncated": total >= MAX_SEARCH_RESULTS,
    }


# ============================================================
# 写操作：新建文件夹 / 上传 / 删除
# ============================================================

def mkdir(workspace_path: str, parent_path: str, name: str) -> dict[str, Any]:
    """在 parent_path 目录下新建一个子文件夹

    - 名称合法性校验
    - 父目录必须存在
    - 同名冲突拒绝
    """
    clean = _check_name(name)
    parent_dir = kb_safe_join(workspace_path, parent_path)
    if not parent_dir.is_dir():
        raise BizException(f"父目录不存在或不是文件夹：{normalize_rel(parent_path) or '/'}")

    target = parent_dir / clean
    if target.exists():
        raise BizException(f"已存在同名项「{clean}」，请更换名称")

    try:
        target.mkdir(parents=False, exist_ok=False)
    except OSError as e:
        raise BizException(f"无法创建文件夹「{clean}」：{e}") from e

    rel = _child_rel(normalize_rel(parent_path), clean)
    return _dir_info(target, rel)


def upload_files(
    workspace_path: str,
    rel_path: str,
    files: Iterable[tuple[str, bytes]],
    overwrite: bool = False,
) -> list[dict[str, Any]]:
    """批量上传文档到 rel_path 目录

    入参 files：[(filename, content_bytes), ...]
    - 文件名只取 basename（防前端误传带路径的文件名）
    - 文件名合法性校验
    - 单文件 ≤ MAX_UPLOAD_BYTES
    - 同名默认拒绝（overwrite=True 时覆盖）
    """
    parent_dir = kb_safe_join(workspace_path, rel_path)
    if not parent_dir.is_dir():
        raise BizException(f"目标目录不存在或不是文件夹：{normalize_rel(rel_path) or '/'}")

    base_rel = normalize_rel(rel_path)
    results: list[dict[str, Any]] = []
    for filename, data in files:
        if not filename:
            raise BizException("上传文件名不能为空")
        clean = _check_name(filename.replace("\\", "/").rsplit("/", 1)[-1])

        if len(data) > MAX_UPLOAD_BYTES:
            raise BizException(
                f"文件「{clean}」过大（>{MAX_UPLOAD_BYTES} 字节），请压缩后重试"
            )

        target = parent_dir / clean
        if target.exists() and not overwrite:
            raise BizException(f"目标已存在同名文件「{clean}」，请先删除或勾选覆盖")
        if target.is_dir():
            raise BizException(f"目标已存在同名文件夹「{clean}」，请更换名称")

        try:
            target.write_bytes(data)
        except OSError as e:
            raise BizException(f"无法写入文件「{clean}」：{e}") from e

        results.append(_file_info(target, _child_rel(base_rel, clean)))

    return results


def delete_entry(workspace_path: str, rel_path: str) -> dict[str, Any]:
    """删除文件或**空**文件夹

    - 文件直接删
    - 文件夹必须为空（否则拒绝，避免误删整棵树）
    - 知识库根目录本身不可删除
    """
    rel = normalize_rel(rel_path)
    if not rel:
        raise BizException("知识库根目录不可删除")

    target = kb_safe_join(workspace_path, rel)
    if not target.exists():
        raise BizException(f"目标不存在：{rel}")

    name = target.name
    type_str = "dir" if target.is_dir() else "file"
    size = target.stat().st_size if target.is_file() else 0

    if target.is_dir():
        try:
            next(target.iterdir())
        except StopIteration:
            pass
        else:
            raise BizException(f"文件夹非空，无法删除：{rel}（请先清空其中的内容）")

    try:
        if target.is_dir():
            target.rmdir()
        else:
            target.unlink()
    except OSError as e:
        raise BizException(f"无法删除「{rel}」：{e}") from e

    return {
        "name": name,
        "path": rel,
        "type": type_str,
        "size": size,
        "modifiedAt": _now_ms(),
    }
