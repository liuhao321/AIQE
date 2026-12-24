"""skill_center 模块业务逻辑

Skill 存放在**当前项目工作空间**下：

    <workspace_path>/.aiqe/skills/<skill-name>/SKILL.md

- 每个 Skill 一个独立目录，目录名 = Skill 名称
- SKILL.md 采用「YAML frontmatter + Markdown 正文」格式：

      ---
      name: my-skill
      description: 一句话说明这个技能做什么
      ---

      # 正文 …

- 列表项（卡片）：名称 / 说明 / 更新时间 / 操作
  - 说明优先取 frontmatter 的 `description`；没有则退化为正文第一段
  - 更新时间取 SKILL.md 的 mtime（没有该文件则取目录 mtime）
- 新增：在 .aiqe/skills 下建目录 + 生成带描述的 SKILL.md
- 删除：整个 Skill 目录删掉
- 上传技能包：上传 zip，按「含 SKILL.md 的目录」识别技能并解压到 .aiqe/skills 下

> Skill 本身**不入库**（正文只存在于工作空间的文件里）。
> 「绑了哪些 Skill」记在智能体中心的 `agent_configs.skills` 字段。

安全约定：
- Skill 名称即目录名 → 严格校验（禁 . / .. / 路径分隔符 / Windows 保留字符）
- zip 解压做 zip-slip 防护（禁止绝对路径、.. 穿越、越界写入）
- 解压总大小与条目数有上限，避免 zip 炸弹
"""
from __future__ import annotations

import io
import re
import shutil
import zipfile
from pathlib import Path

import yaml

from app.core.exceptions import BizException, Conflict, NotFound
from app.modules.skill_center import _paths as paths

# 单个 SKILL.md 读取上限（字节）
MAX_SKILL_MD_BYTES = 512 * 1024

# zip 上传大小上限（字节）
MAX_UPLOAD_BYTES = 20 * 1024 * 1024

# zip 解压后总大小上限（字节）
MAX_UNZIP_BYTES = 100 * 1024 * 1024

# zip 内条目数上限
MAX_ZIP_MEMBERS = 2000

# 说明文案最大长度（超出截断）
MAX_DESCRIPTION_LEN = 200


# ============================================================
# SKILL.md 解析 / 生成
# ============================================================

def _read_text(path: Path) -> str:
    """读取文本文件（最多 MAX_SKILL_MD_BYTES 字节，按 utf-8 解码，失败返回空串）"""
    try:
        raw = path.read_bytes()[:MAX_SKILL_MD_BYTES]
    except OSError:
        return ""
    return raw.decode("utf-8", errors="replace")


def _split_frontmatter(text: str) -> tuple[dict, str]:
    """拆出 YAML frontmatter

    返回 (meta_dict, body)。没有 frontmatter 时返回 ({}, 原文)。
    """
    if not text:
        return {}, ""
    # 去掉 BOM
    text = text.lstrip("﻿")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text

    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() in ("---", "..."):
            end = i
            break
    if end is None:
        return {}, text

    raw = "\n".join(lines[1:end])
    # 去掉 frontmatter 结束符与正文之间的空行，编辑器里不要开头空一行
    body = "\n".join(lines[end + 1:]).lstrip("\n")
    try:
        data = yaml.safe_load(raw) or {}
    except yaml.YAMLError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    return data, body


def _first_line_summary(body: str, limit: int = MAX_DESCRIPTION_LEN) -> str:
    """取正文里第一行「有内容」的文字当作说明兜底

    跳过空行、Markdown 标题（#）、列表符号；找不到返回空串。
    """
    for raw_line in (body or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#"):
            continue
        line = re.sub(r"^[-*+]\s+", "", line)
        line = re.sub(r"^\d+[.)]\s+", "", line)
        line = line.strip()
        if not line:
            continue
        return line[:limit]
    return ""


def build_skill_md(name: str, description: str, content: str) -> str:
    """生成 SKILL.md 全文（frontmatter + 正文）"""
    front = yaml.safe_dump(
        {"name": name, "description": description or ""},
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    ).strip()
    body = (content or "").strip()
    if not body:
        body = f"# {name}"
    return f"---\n{front}\n---\n\n{body}\n"


# ============================================================
# 内部：把 Skill 目录转成输出结构
# ============================================================

def _count_files(dir_path: Path) -> int:
    """统计目录下的文件数（递归）"""
    try:
        return sum(1 for p in dir_path.rglob("*") if p.is_file())
    except OSError:
        return 0


def _mtime_ms(path: Path) -> int:
    """文件/目录的最后修改时间（毫秒）"""
    try:
        return int(path.stat().st_mtime * 1000)
    except OSError:
        return 0


def _describe(dir_path: Path) -> dict:
    """把一个 Skill 目录转成输出结构"""
    name = dir_path.name
    md_file = dir_path / paths.SKILL_FILE_NAME
    has_file = md_file.is_file()

    description = ""
    if has_file:
        meta, body = _split_frontmatter(_read_text(md_file))
        raw_desc = meta.get("description")
        description = str(raw_desc).strip() if raw_desc is not None else ""
        if not description:
            description = _first_line_summary(body)

    return {
        "name": name,
        "description": description[:MAX_DESCRIPTION_LEN],
        "updatedAt": _mtime_ms(md_file if has_file else dir_path),
        "path": f"{paths.AIQE_DIR_NAME}/{paths.SKILLS_DIR_NAME}/{name}",
        "hasSkillFile": has_file,
        "fileCount": _count_files(dir_path),
    }


# ============================================================
# 对外业务
# ============================================================

def list_skills(workspace_path: str) -> list[dict]:
    """列出当前项目维护的 Skill，平台内置技能由运行时自动提供。"""
    return [
        _describe(d)
        for d in paths.list_skill_dirs(workspace_path)
        if not paths.is_builtin_copy(workspace_path, d.name)
    ]


def get_skill(workspace_path: str, name: str) -> dict:
    """读取单个 Skill

    返回：
      {
        ...列表字段,
        "content":     SKILL.md 正文（已剥离 frontmatter）—— 编辑器改的就是它
        "raw":         SKILL.md 全文（含 frontmatter）—— 原文预览
        "frontmatter": 解析出的元信息 dict
      }
    """
    if not paths.is_valid_name(name):
        raise BizException("Skill 名称不合法")
    target = paths.skill_dir(workspace_path, name)
    if not target.is_dir():
        raise NotFound(f"Skill「{name}」不存在")

    data = _describe(target)
    md_file = target / paths.SKILL_FILE_NAME
    raw = _read_text(md_file) if md_file.is_file() else ""
    meta, body = _split_frontmatter(raw)
    data["raw"] = raw
    data["content"] = body
    data["frontmatter"] = meta
    return data


def update_skill(workspace_path: str, name: str, description: str, content: str) -> dict:
    """保存 Skill：把「说明 + 正文」写回 <skills>/<name>/SKILL.md

    - 目录名（= Skill 名称）不可改，这里只改文件内容
    - 原 frontmatter 里的**其它字段原样保留**，只覆盖 name / description
    - 正文为空时用 `# <name>` 占位（与新增保持一致）
    - 写回后 mtime 变了 → 列表里的「更新时间」随之更新
    """
    if not paths.is_valid_name(name):
        raise BizException("Skill 名称不合法")
    target = paths.skill_dir(workspace_path, name)
    if not target.is_dir():
        raise NotFound(f"Skill「{name}」不存在")

    md_file = target / paths.SKILL_FILE_NAME
    raw = _read_text(md_file) if md_file.is_file() else ""
    meta, _old_body = _split_frontmatter(raw)

    # name / description 置顶，其余字段按原顺序保留
    rest = {k: v for k, v in meta.items() if k not in ("name", "description")}
    new_meta = {
        "name": name,
        "description": (description or "").strip(),
        **rest,
    }

    front = yaml.safe_dump(
        new_meta, allow_unicode=True, sort_keys=False, default_flow_style=False
    ).strip()
    body = (content or "").strip() or f"# {name}"
    new_text = f"---\n{front}\n---\n\n{body}\n"

    try:
        # 用 write_bytes 而不是 write_text：避免 Windows 上 \n 被转成 \r\n
        md_file.write_bytes(new_text.encode("utf-8"))
    except OSError as e:
        raise BizException(f"无法写入 SKILL.md：{e}") from e

    return get_skill(workspace_path, name)


def create_skill(workspace_path: str, name: str, description: str, content: str) -> dict:
    """新增 Skill：在 .aiqe/skills 下建目录 + 生成带描述的 SKILL.md"""
    name = (name or "").strip()
    if not name:
        raise BizException("请输入 Skill 名称")
    if not paths.is_valid_name(name):
        raise BizException(
            "Skill 名称不合法：不能包含 / \\ : * ? \" < > | 等特殊字符，"
            "不能以 . 开头或结尾，长度需在 1-100 之间"
        )

    target = paths.skill_dir(workspace_path, name)
    if target.exists():
        raise Conflict(f"Skill「{name}」已存在")

    try:
        target.mkdir(parents=True, exist_ok=False)
    except OSError as e:
        raise BizException(f"无法创建 Skill 目录「{name}」：{e}") from e

    md_file = target / paths.SKILL_FILE_NAME
    try:
        # 用 write_bytes 而不是 write_text：避免 Windows 上 \n 被转成 \r\n
        md_file.write_bytes(
            build_skill_md(name, (description or "").strip(), content or "").encode("utf-8")
        )
    except OSError as e:
        # 写失败要回滚目录，避免留下半个 Skill
        shutil.rmtree(target, ignore_errors=True)
        raise BizException(f"无法写入 SKILL.md：{e}") from e

    return _describe(target)


def delete_skill(workspace_path: str, name: str) -> dict:
    """删除 Skill：整个目录删掉"""
    if not paths.is_valid_name(name):
        raise BizException("Skill 名称不合法")
    target = paths.skill_dir(workspace_path, name)
    if not target.is_dir():
        raise NotFound(f"Skill「{name}」不存在")

    data = _describe(target)
    try:
        shutil.rmtree(target)
    except OSError as e:
        raise BizException(f"无法删除 Skill「{name}」：{e}") from e
    return data


# ============================================================
# 上传技能包（zip）
# ============================================================

def _zip_member_parts(filename: str) -> list[str]:
    """把 zip 内成员名拆成安全的路径段（拒绝绝对路径与 ..）"""
    norm = (filename or "").replace("\\", "/")
    if norm.startswith("/") or (len(norm) > 1 and norm[1] == ":"):
        raise BizException(f"压缩包内含非法路径：{filename}")
    parts = [p for p in norm.split("/") if p and p != "."]
    if any(p == ".." for p in parts):
        raise BizException(f"压缩包内含非法路径：{filename}")
    return parts


def _find_skill_roots(zf: zipfile.ZipFile, zip_stem: str) -> list[tuple[str, str]]:
    """在 zip 里找出所有「技能根」

    技能根 = 直接包含 SKILL.md 的目录；返回 [(根目录前缀, 技能名)]。
    若 SKILL.md 直接位于压缩包根目录，则技能名取压缩包文件名。
    """
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for info in zf.infolist():
        if info.is_dir():
            continue
        parts = _zip_member_parts(info.filename)
        if not parts:
            continue
        if parts[-1].lower() != paths.SKILL_FILE_NAME.lower():
            continue
        if len(parts) >= 2:
            root = "/".join(parts[:-1])
            name = parts[-2]
        else:
            root = ""
            name = zip_stem
        if not paths.is_valid_name(name):
            name = paths.sanitize_name(name)
        if not name or name in seen:
            continue
        seen.add(name)
        found.append((root, name))
    return found


def _extract_skill(zf: zipfile.ZipFile, root: str, name: str, dest_root: Path, budget: list[int]) -> None:
    """把 zip 中某个技能根下的内容解压到 dest_root/name/

    budget 是跨技能共享的解压字节预算（[已写入字节数]），保证整包解压后不超过 MAX_UNZIP_BYTES。
    """
    dest = dest_root / name
    prefix = f"{root}/" if root else ""

    for info in zf.infolist():
        parts = _zip_member_parts(info.filename)
        if not parts:
            continue
        norm = "/".join(parts)
        if prefix:
            if not norm.startswith(prefix):
                continue
            rel_parts = parts[len(root.split("/")):]
        else:
            rel_parts = parts

        if not rel_parts:
            continue

        target = dest.joinpath(*rel_parts)
        # 二次防护：resolve 后必须仍在 dest 之内
        try:
            if not target.resolve().is_relative_to(dest.resolve()):
                raise BizException(f"压缩包内含非法路径：{info.filename}")
        except (OSError, ValueError) as e:
            raise BizException(f"压缩包内含非法路径：{info.filename}") from e

        if info.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue

        # 先按 zip 头声明的大小粗筛（可被伪造，所以下面还有实际字节兜底）
        budget[0] += info.file_size
        if budget[0] > MAX_UNZIP_BYTES:
            raise BizException("压缩包解压后体积过大，已拒绝导入")

        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            with zf.open(info) as src, open(target, "wb") as out:
                # 按**实际写入字节数**兜底：zip 头里的 file_size 可以被伪造，
                # 光看它挡不住真正的 zip 炸弹
                while True:
                    chunk = src.read(64 * 1024)
                    if not chunk:
                        break
                    budget[0] += len(chunk)
                    if budget[0] > MAX_UNZIP_BYTES:
                        raise BizException("压缩包解压后体积过大，已拒绝导入")
                    out.write(chunk)
        except (OSError, zipfile.BadZipFile) as e:
            raise BizException(f"解压文件「{info.filename}」失败：{e}") from e


def upload_skill_package(workspace_path: str, filename: str, data: bytes) -> list[dict]:
    """上传技能包（zip）并解压到当前项目的 .aiqe/skills 下

    返回新建的 Skill 列表。
    """
    if not data:
        raise BizException("上传文件为空")
    if len(data) > MAX_UPLOAD_BYTES:
        raise BizException(f"压缩包过大（>{MAX_UPLOAD_BYTES} 字节），请压缩后重试")
    if not (filename or "").lower().endswith(".zip"):
        raise BizException("只支持 .zip 格式的技能包")

    zip_stem = paths.sanitize_name(filename.rsplit(".", 1)[0])
    if not zip_stem:
        raise BizException("压缩包文件名不合法")

    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise BizException(f"压缩包解析失败：{e}") from e

    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_ZIP_MEMBERS:
            raise BizException("压缩包内文件过多，已拒绝导入")

        roots = _find_skill_roots(zf, zip_stem)
        if not roots:
            raise BizException("压缩包中未找到 SKILL.md，请确认技能包结构")

        dest_root = paths.skills_root(workspace_path)

        # 目标重名检查 + 解压
        created: list[dict] = []
        budget = [0]   # 整包共享的解压字节预算
        for root, name in roots:
            target = dest_root / name
            if target.exists():
                raise Conflict(f"Skill「{name}」已存在，请先删除后再导入")
            _extract_skill(zf, root, name, dest_root, budget)
            created.append(_describe(target))

        return created
