"""workspace 模块业务逻辑：初始化预置目录树 + 扫描 1/2 级目录 + 递归文件树 + 读文件 + CRUD

- init_workspace(path)：依据 PRESET_FOLDERS 在指定路径下创建预置目录
- scan_workspace(path)：返回 1 级目录 + 其下 2 级子目录（仅目录，跳过文件）
- build_file_tree(workspace_path, rel_path)：递归扫描，返回完整文件树
- safe_join(workspace_path, rel_path)：路径安全校验，拦截 .. 与绝对路径
- read_project_file(workspace_path, rel_path, max_bytes)：读取文本文件（限大小）
- mkdir / create_file / rename / move / delete_item / save_file / upload_files / make_zip：
  CRUD 业务，统一抛 BizException
- is_preset_folder / assert_not_preset：预置保护
- assert_dir_empty：删除非空目录保护
- validate_name：文件名合法性
"""
import locale
import re
import time
import zipfile
from pathlib import Path
from typing import Any, Iterable
from io import BytesIO

from app.core.exceptions import BizException

# 排序：使用 locale.strcoll 以获得中文友好的字典序
# 启动时尝试设置中文 locale；失败则回退默认（ASCII）排序
try:
    locale.setlocale(locale.LC_COLLATE, "zh_CN.UTF-8")
except locale.Error:
    try:
        locale.setlocale(locale.LC_COLLATE, "")
    except locale.Error:
        pass

# 读文件大小上限（字节）：超过则拒绝
MAX_FILE_BYTES = 256 * 1024

# 保存文件大小上限（字节）：超过则拒绝
MAX_SAVE_BYTES = 2 * 1024 * 1024

# 上传单文件大小上限（字节）：超过则拒绝
MAX_UPLOAD_BYTES = 20 * 1024 * 1024

# 文件名合法性：禁止 / \ : * ? " < > | 等 Windows 保留字符；长度 1..100
_NAME_RE = re.compile(r"^[^/\\:*?\"<>|]{1,100}$")


def _now_ms() -> int:
    return int(time.time() * 1000)


def init_workspace(workspace_path: str) -> list[str]:
    """在工作空间下创建预置目录，返回实际新建的目录名列表

    - 若目录已存在则跳过
    - 若路径无法创建则抛 BizException
    """
    root = Path(workspace_path)
    try:
        root.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise BizException(f"无法创建工作目录「{workspace_path}」：{e}") from e

    # 延迟导入避免循环
    from app.modules.workspace.presets import get_preset_folders

    created: list[str] = []
    for name in get_preset_folders():
        d = root / name
        if not d.exists():
            try:
                d.mkdir(parents=True, exist_ok=True)
                created.append(name)
            except OSError as e:
                raise BizException(f"无法创建预置目录「{name}」：{e}") from e
    return created


def _scan_one_level(parent: Path) -> list[dict[str, Any]]:
    """扫描 parent 下的直接子目录"""
    out: list[dict[str, Any]] = []
    try:
        items = sorted([p for p in parent.iterdir() if p.is_dir()], key=lambda x: x.name)
    except OSError:
        return out
    for d in items:
        out.append({"name": d.name, "path": str(d)})
    return out


def scan_workspace(workspace_path: str) -> dict[str, Any]:
    """扫描工作空间目录：返回 1 级 + 2 级目录

    返回结构：
    {
      "workspacePath": "...",
      "exists": True/False,
      "firstLevel": [{"name": "...", "path": "...", "children": [...]}]
    }

    注：仅扫描目录（忽略文件）；不存在时 firstLevel 为空，exists 为 False。
    """
    root = Path(workspace_path)
    if not root.exists() or not root.is_dir():
        return {
            "workspacePath": str(root),
            "exists": False,
            "firstLevel": [],
        }

    first_level = _scan_one_level(root)
    result = []
    for entry in first_level:
        sub = _scan_one_level(Path(entry["path"]))
        result.append({
            "name": entry["name"],
            "path": entry["path"],
            "children": sub,
        })

    return {
        "workspacePath": str(root),
        "exists": True,
        "firstLevel": result,
    }


# ============================================================
# 文件树（递归）+ 安全路径校验 + 读文件
# ============================================================

def safe_join(workspace_path: str, rel_path: str) -> Path:
    """把 workspace_path + rel_path 安全地合并为一个绝对路径

    安全规则：
      1. rel_path 不能是绝对路径
      2. 规范化后的路径必须仍在 workspace_path 之下（拒绝 .. 逃逸）
      3. workspace_path 必须存在

    抛 BizException 表示非法访问或工作空间不存在。
    """
    if rel_path and (rel_path.startswith("/") or rel_path.startswith("\\") or
                     (len(rel_path) >= 2 and rel_path[1] == ":")):
        raise BizException("非法的访问路径：禁止绝对路径")

    root = Path(workspace_path).resolve()
    if not root.exists() or not root.is_dir():
        raise BizException("工作空间目录不存在")

    # 把 rel_path 当作相对路径处理（PurePosixPath / PureWindowsPath 都行，用 Path 更通用）
    rel_clean = rel_path.replace("\\", "/").strip("/")
    if not rel_clean:
        target = root
    else:
        # 关键：先逐段解析，再判定是否在 root 之下
        # 拒绝任何含 '..' 的段
        parts = [p for p in rel_clean.split("/") if p and p != "."]
        if any(p == ".." for p in parts):
            raise BizException("非法的访问路径：禁止目录穿越")
        try:
            target = root.joinpath(*parts).resolve()
        except OSError as e:
            raise BizException(f"无法解析路径「{rel_path}」：{e}") from e

    # 二次防护：resolve 后仍必须位于 root 之内
    try:
        if not target.is_relative_to(root):
            raise BizException("非法的访问路径：超出工作空间范围")
    except (ValueError, OSError) as e:
        raise BizException(f"非法的访问路径：{e}") from e

    return target


def _node_sort_key(node: dict[str, Any]) -> tuple[int, str]:
    """排序键：先按 type（dir=0 在前，file=1 在后），再按中文 collation"""
    return (0 if node["type"] == "dir" else 1, locale.strcoll(node["name"].lower(), ""))


def _scan_recursive(parent: Path, parent_rel: str, max_depth: int, cur_depth: int = 0) -> list[dict[str, Any]]:
    """递归扫描 parent 下的所有项（深度限制）

    - 跳过以 . 开头的隐藏文件/目录
    - 返回结构：[{name, type, extension, parentPath, children}]
    """
    if cur_depth >= max_depth:
        return []
    out: list[dict[str, Any]] = []
    try:
        entries = list(parent.iterdir())
    except OSError:
        return out

    # 先分类
    dirs: list[Path] = []
    files: list[Path] = []
    for p in entries:
        # 隐藏过滤
        if p.name.startswith("."):
            continue
        if p.is_dir():
            dirs.append(p)
        elif p.is_file():
            files.append(p)
        # 其它（符号链接/设备）忽略

    # 中文 collation 排序
    dirs.sort(key=lambda x: locale.strcoll(x.name.lower(), ""))
    files.sort(key=lambda x: locale.strcoll(x.name.lower(), ""))

    for d in dirs:
        rel = f"{parent_rel}/{d.name}" if parent_rel else d.name
        out.append({
            "name": d.name,
            "type": "dir",
            "extension": "",
            "parentPath": parent_rel,
            "children": _scan_recursive(d, rel, max_depth, cur_depth + 1),
        })
    for f in files:
        rel = f"{parent_rel}/{f.name}" if parent_rel else f.name
        # 扩展名：取 . 之后的最后一段（小写）
        ext = ""
        if "." in f.name:
            ext = f.name.rsplit(".", 1)[1].lower()
        out.append({
            "name": f.name,
            "type": "file",
            "extension": ext,
            "parentPath": parent_rel,
            "children": [],
        })

    return out


def build_file_tree(workspace_path: str, rel_path: str = "", max_depth: int = 10) -> tuple[str, list[dict[str, Any]]]:
    """递归扫描项目工作空间下的完整文件树

    入参：
      workspace_path: 项目工作空间根目录（来自 projects.workspace_path）
      rel_path: 工作空间内的相对路径；空字符串表示扫描整个工作空间
      max_depth: 最大递归深度（默认 10，前端可指定）

    返回 (normalized_rel_path, nodes)：
      - normalized_rel_path：规范化后的相对路径（供前端回显）
      - nodes：每项含 name / type / extension / parentPath / children

    异常：
      - BizException：路径非法 / 目录不存在
    """
    target = safe_join(workspace_path, rel_path)
    if not target.is_dir():
        raise BizException(f"目录不存在或不是文件夹：{rel_path or '/'}")

    normalized = rel_path.replace("\\", "/").strip("/")
    nodes = _scan_recursive(target, normalized, max_depth=max_depth, cur_depth=0)
    return normalized, nodes


def read_project_file(workspace_path: str, rel_path: str, max_bytes: int = MAX_FILE_BYTES) -> dict[str, Any]:
    """读取工作空间内的文本文件（用于前端预览）

    安全：复用 safe_join 防 .. 逃逸
    限制：
      - 文件大小 ≤ max_bytes（默认 256KB），否则抛 BizException
      - 仅读文本文件（二进制文件内容以 base64 形式返回，便于前端区分）

    返回：
      {
        "name": str,
        "path": str,        # 相对工作空间的路径
        "size": int,
        "modifiedAt": int,  # 毫秒
        "extension": str,
        "isText": bool,
        "content": str,     # 文本文件为原文；二进制为 base64
        "encoding": "utf-8" | "base64"
      }
    """
    target = safe_join(workspace_path, rel_path)
    if not target.is_file():
        raise BizException(f"文件不存在：{rel_path}")

    stat = target.stat()
    if stat.st_size > max_bytes:
        raise BizException(
            f"文件过大（{stat.st_size} 字节 > {max_bytes}），不支持预览"
        )

    # 扩展名
    ext = ""
    if "." in target.name:
        ext = target.name.rsplit(".", 1)[1].lower()

    # 简单文本/二进制判定：尝试以 utf-8 解码；不能则视作二进制
    raw = target.read_bytes()
    try:
        text = raw.decode("utf-8")
        return {
            "name": target.name,
            "path": rel_path.replace("\\", "/").strip("/"),
            "size": stat.st_size,
            "modifiedAt": int(stat.st_mtime * 1000),
            "extension": ext,
            "isText": True,
            "content": text,
            "encoding": "utf-8",
        }
    except UnicodeDecodeError:
        import base64
        return {
            "name": target.name,
            "path": rel_path.replace("\\", "/").strip("/"),
            "size": stat.st_size,
            "modifiedAt": int(stat.st_mtime * 1000),
            "extension": ext,
            "isText": False,
            "content": base64.b64encode(raw).decode("ascii"),
            "encoding": "base64",
        }


# ============================================================
# 文件夹 / 文件 CRUD（新增）
# ============================================================

def validate_name(name: str) -> None:
    """校验新建/重命名使用的名称合法性"""
    if not name or not name.strip():
        raise BizException("名称不能为空")
    name = name.strip()
    if not _NAME_RE.match(name):
        raise BizException(
            f"名称「{name}」不合法：不能包含 / \\ : * ? \" < > | 等特殊字符，且长度需在 1-100 之间"
        )


def _normalize_rel(rel_path: str) -> str:
    """统一用 / 分隔，并去前后 /"""
    return (rel_path or "").replace("\\", "/").strip("/")


def is_preset_folder(rel_path: str) -> bool:
    """判断 rel_path 是否就是预置文件夹本身（不含其下子项）

    - "AI-测试用例" → True（预置根目录）
    - "AI-测试用例/正常用例" → False（预置下的子目录允许操作）
    - "AI-测试用例/test.txt" → False（预置下的文件允许操作）
    """
    rel = _normalize_rel(rel_path)
    if not rel:
        return False
    # 延迟导入避免循环
    from app.modules.workspace.presets import get_preset_folders
    return rel in get_preset_folders()


def is_path_under_preset(rel_path: str) -> bool:
    """判断 rel_path 是否在预置文件夹内部（含预置本身）

    - "AI-测试用例" → True
    - "AI-测试用例/正常用例" → True
    - "其它/test.txt" → False
    """
    rel = _normalize_rel(rel_path)
    if not rel:
        return False
    first = rel.split("/", 1)[0]
    from app.modules.workspace.presets import get_preset_folders
    return first in get_preset_folders()


def assert_not_preset(rel_path: str, action: str = "操作") -> None:
    """若 rel_path 是预置文件夹本身，则拒绝（其下子项允许操作）"""
    if is_preset_folder(rel_path):
        rel = _normalize_rel(rel_path)
        raise BizException(f"预置文件夹不可{action}：{rel}")


def assert_dir_empty(target: Path, rel_path: str) -> None:
    """目录非空拒绝（用于删除前的安全检查）"""
    try:
        # 含隐藏项也算非空
        next(target.iterdir())
    except StopIteration:
        return
    raise BizException(f"目录非空，无法删除：{rel_path}（请先清空目录中的所有内容）")


def mkdir(workspace_path: str, parent_path: str, name: str) -> dict[str, Any]:
    """在工作空间下创建新目录

    - 校验父目录存在
    - 同名冲突抛 BizException
    - 返回新目录的信息（path/name/type/modifiedAt）
    """
    validate_name(name)
    parent_dir = safe_join(workspace_path, parent_path)
    if not parent_dir.is_dir():
        raise BizException(f"父目录不存在或不是文件夹：{parent_path or '/'}")

    target = parent_dir / name
    if target.exists():
        raise BizException(f"已存在同名项「{name}」，请更换名称")

    try:
        target.mkdir(parents=False, exist_ok=False)
    except OSError as e:
        raise BizException(f"无法创建目录「{name}」：{e}") from e

    rel = _normalize_rel(f"{_normalize_rel(parent_path)}/{name}")
    stat = target.stat()
    return {
        "path": rel,
        "name": name,
        "type": "dir",
        "size": 0,
        "modifiedAt": int(stat.st_mtime * 1000),
    }


# Markdown 新建文件的默认内容
_DEFAULT_MD_TEMPLATE = """---
convert: none
---

# {title}

"""


def create_file(workspace_path: str, parent_path: str, name: str, content: str | None = None) -> dict[str, Any]:
    """新建文件

    - name 无扩展名 → 自动补 .md 并生成默认 Markdown 内容
    - name 含扩展名 → 直接按指定扩展名写
    - content 为 None 时使用 Markdown 模板（仅当扩展名为 .md/.markdown 时）；否则为空
    - 同名冲突抛 BizException
    """
    validate_name(name)

    # 自动补 .md
    if "." not in name:
        name = name + ".md"

    parent_dir = safe_join(workspace_path, parent_path)
    if not parent_dir.is_dir():
        raise BizException(f"父目录不存在或不是文件夹：{parent_path or '/'}")

    target = parent_dir / name
    if target.exists():
        raise BizException(f"已存在同名项「{name}」，请更换名称")

    # 决定初始内容
    if content is None:
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext in ("md", "markdown"):
            title = name.rsplit(".", 1)[0]
            content = _DEFAULT_MD_TEMPLATE.format(title=title)
        else:
            content = ""
    else:
        if len(content.encode("utf-8")) > MAX_SAVE_BYTES:
            raise BizException(f"文件内容过大（>{MAX_SAVE_BYTES} 字节），请缩减后重试")

    try:
        target.write_bytes(content.encode("utf-8"))
    except OSError as e:
        raise BizException(f"无法写入文件「{name}」：{e}") from e

    rel = _normalize_rel(f"{_normalize_rel(parent_path)}/{name}")
    stat = target.stat()
    return {
        "path": rel,
        "name": name,
        "type": "file",
        "size": stat.st_size,
        "modifiedAt": int(stat.st_mtime * 1000),
    }


def rename_item(workspace_path: str, rel_path: str, new_name: str) -> dict[str, Any]:
    """重命名文件夹或文件（不能跨越目录）

    - 校验 new_name 合法
    - 校验源存在
    - 校验目标未占用
    - 预置文件夹（含其下子项）禁止重命名
    """
    validate_name(new_name)

    src = safe_join(workspace_path, rel_path)
    if not src.exists():
        raise BizException(f"源项不存在：{rel_path}")
    assert_not_preset(rel_path, action="重命名")

    if src.name == new_name:
        # 重命名为同名视为 no-op，返回当前信息
        stat = src.stat()
        return {
            "path": _normalize_rel(rel_path),
            "name": new_name,
            "type": "dir" if src.is_dir() else "file",
            "size": stat.st_size if src.is_file() else 0,
            "modifiedAt": int(stat.st_mtime * 1000),
        }

    target = src.with_name(new_name)
    if target.exists():
        raise BizException(f"已存在同名项「{new_name}」，请更换名称")

    try:
        src.rename(target)
    except OSError as e:
        raise BizException(f"无法重命名为「{new_name}」：{e}") from e

    src_rel = _normalize_rel(rel_path)
    src_parent = src_rel.rsplit("/", 1)[0] if "/" in src_rel else ""
    new_rel = _normalize_rel(f"{src_parent}/{new_name}")
    stat = target.stat()
    return {
        "path": new_rel,
        "name": new_name,
        "type": "dir" if target.is_dir() else "file",
        "size": stat.st_size if target.is_file() else 0,
        "modifiedAt": int(stat.st_mtime * 1000),
    }


def move_item(workspace_path: str, rel_path: str, target_dir: str) -> dict[str, Any]:
    """把目录或文件移动到 target_dir 下

    - target_dir 必须存在且是目录
    - 移动后路径 = target_dir/<原名>
    - 目标位置冲突 → BizException
    - 预置文件夹禁止移出（源是预置的拒绝）；但允许在预置内移动（即 target_dir 是预置根）
    - 不允许把目录移到自己的子目录下（会形成环）
    """
    src = safe_join(workspace_path, rel_path)
    if not src.exists():
        raise BizException(f"源项不存在：{rel_path}")
    assert_not_preset(rel_path, action="移动")

    target_parent = safe_join(workspace_path, target_dir)
    if not target_parent.is_dir():
        raise BizException(f"目标目录不存在或不是文件夹：{target_dir or '/'}")

    # 禁止移到自身内部（包含自身等于目标父目录）
    if src.is_dir():
        try:
            if target_parent.is_relative_to(src):
                raise BizException("不能把目录移动到自身或其子目录下")
        except (ValueError, OSError):
            pass

    target = target_parent / src.name
    if target.exists():
        raise BizException(f"目标位置已存在同名项「{src.name}」，请先处理冲突")

    try:
        src.rename(target)
    except OSError as e:
        raise BizException(f"无法移动到「{target_dir or '/'}」：{e}") from e

    new_rel = _normalize_rel(f"{_normalize_rel(target_dir)}/{src.name}")
    stat = target.stat()
    return {
        "path": new_rel,
        "name": src.name,
        "type": "dir" if target.is_dir() else "file",
        "size": stat.st_size if target.is_file() else 0,
        "modifiedAt": int(stat.st_mtime * 1000),
    }


def delete_item(workspace_path: str, rel_path: str) -> dict[str, Any]:
    """删除文件或目录

    - 文件直接删
    - 目录必须为空（否则抛 BizException），避免误删
    - 预置文件夹（含其下子项）禁止删除
    - 返回被删除项的信息
    """
    src = safe_join(workspace_path, rel_path)
    if not src.exists():
        raise BizException(f"源项不存在：{rel_path}")
    assert_not_preset(rel_path, action="删除")

    name = src.name
    type_str = "dir" if src.is_dir() else "file"
    size = src.stat().st_size if src.is_file() else 0

    if src.is_dir():
        assert_dir_empty(src, rel_path)

    try:
        if src.is_dir():
            src.rmdir()
        else:
            src.unlink()
    except OSError as e:
        raise BizException(f"无法删除「{rel_path}」：{e}") from e

    return {
        "path": _normalize_rel(rel_path),
        "name": name,
        "type": type_str,
        "size": size,
        "modifiedAt": _now_ms(),
    }


def save_file(workspace_path: str, rel_path: str, content: str) -> dict[str, Any]:
    """保存文本文件内容（覆盖写入 utf-8）

    - 仅支持已存在的文本文件
    - 大小限制 ≤ MAX_SAVE_BYTES
    - 不支持二进制（前端应在保存前判断）
    """
    if content is None:
        raise BizException("内容不能为空")
    if len(content.encode("utf-8")) > MAX_SAVE_BYTES:
        raise BizException(f"文件内容过大（>{MAX_SAVE_BYTES} 字节），请缩减后重试")

    target = safe_join(workspace_path, rel_path)
    if not target.is_file():
        raise BizException(f"文件不存在或不是文件：{rel_path}")

    try:
        target.write_bytes(content.encode("utf-8"))
    except OSError as e:
        raise BizException(f"无法写入文件「{rel_path}」：{e}") from e

    stat = target.stat()
    ext = ""
    if "." in target.name:
        ext = target.name.rsplit(".", 1)[1].lower()
    return {
        "path": _normalize_rel(rel_path),
        "name": target.name,
        "type": "file",
        "size": stat.st_size,
        "modifiedAt": int(stat.st_mtime * 1000),
        "extension": ext,
    }


def upload_files(
    workspace_path: str,
    parent_path: str,
    files: Iterable[tuple[str, bytes]],
    overwrite: bool = False,
) -> list[dict[str, Any]]:
    """批量上传文件到 parent_path

    入参 files：[(filename, content_bytes), ...]
    - 同名冲突默认拒绝（overwrite=False）；overwrite=True 时覆盖
    - 单文件大小限制 ≤ MAX_UPLOAD_BYTES
    - 文件名合法性校验
    - 返回写入的文件信息列表
    """
    parent_dir = safe_join(workspace_path, parent_path)
    if not parent_dir.is_dir():
        raise BizException(f"父目录不存在或不是文件夹：{parent_path or '/'}")

    results: list[dict[str, Any]] = []
    for filename, data in files:
        if not filename:
            raise BizException("上传文件名不能为空")
        # 文件名里只取 basename（防止前端误传带路径的文件名）
        clean_name = filename.replace("\\", "/").rsplit("/", 1)[-1]
        validate_name(clean_name)

        if len(data) > MAX_UPLOAD_BYTES:
            raise BizException(
                f"文件「{clean_name}」过大（>{MAX_UPLOAD_BYTES} 字节），请压缩后重试"
            )

        target = parent_dir / clean_name
        if target.exists() and not overwrite:
            raise BizException(
                f"目标已存在同名文件「{clean_name}」，请先删除或勾选覆盖"
            )

        try:
            target.write_bytes(data)
        except OSError as e:
            raise BizException(f"无法写入文件「{clean_name}」：{e}") from e

        stat = target.stat()
        ext = ""
        if "." in clean_name:
            ext = clean_name.rsplit(".", 1)[1].lower()
        results.append({
            "path": _normalize_rel(f"{_normalize_rel(parent_path)}/{clean_name}"),
            "name": clean_name,
            "type": "file",
            "size": stat.st_size,
            "modifiedAt": int(stat.st_mtime * 1000),
            "extension": ext,
        })

    return results


def make_zip(workspace_path: str, rel_path: str) -> tuple[bytes, str]:
    """把目录打包成 zip，返回 (zip_bytes, filename)

    - 文件直接打包（单文件 zip），文件名保持原样
    - 目录递归打包，根目录名为 zip 文件名
    - 预置文件夹禁止打包（预置内可用，但不允许把整个预置根打包带走）
    """
    src = safe_join(workspace_path, rel_path)
    if not src.exists():
        raise BizException(f"源项不存在：{rel_path}")

    if src.is_file():
        # 单文件打包：直接生成只含该文件的 zip（保留原文件名）
        buf = BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(src, arcname=src.name)
        return buf.getvalue(), f"{src.name}.zip"

    # 目录打包
    if is_preset_folder(rel_path):
        raise BizException(f"预置文件夹不可打包下载：{rel_path}")

    # 目录必须存在
    if not src.is_dir():
        raise BizException(f"不是有效的目录：{rel_path}")

    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in src.rglob("*"):
            # 跳过隐藏
            if p.name.startswith("."):
                continue
            arcname = p.relative_to(src).as_posix()
            if p.is_dir():
                # 目录条目（保持空目录也能下载）
                zf.write(p, arcname=arcname + "/")
            else:
                zf.write(p, arcname=arcname)
    return buf.getvalue(), f"{src.name}.zip"