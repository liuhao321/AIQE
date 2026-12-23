"""knowledge 模块测试

- 文件夹树（只含目录 / 递归 / 隐藏过滤 / 中文排序）
- 当前目录条目列表（目录在前文件在后 / 路径穿越被拒）
- 全库搜索（按文件名 / 递归 / 不区分大小写 / 只匹配文件）
- 新建文件夹（成功 / 重名 / 非法名 / 父目录不存在）
- 上传文档（单个 / 多个 / 重名拒绝 / overwrite 覆盖 / 超 20MB 拒绝）
- 删除（文件 / 空目录 / 非空目录拒绝 / 知识库根目录拒绝）
- 鉴权：不带 token → 401
"""
from pathlib import Path

import pytest

from app.config import settings


# ============================================================
# 辅助
# ============================================================

def _create_project(client, auth_header, name, workspace_path=None):
    payload = {"name": name}
    if workspace_path:
        payload["workspace_path"] = workspace_path
    r = client.post("/api/projects", headers=auth_header, json=payload)
    assert r.json()["ok"] is True, r.json()
    return r.json()["data"]


def _kb_project(client, auth_header, tmp_path, monkeypatch, name="知识库项目"):
    """建项目并把工作空间重定向到 tmp_path 下，返回 (project, 知识库根目录路径)"""
    fake_root = tmp_path / "aiqe_kb"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))
    p = _create_project(client, auth_header, name)
    ws = Path(p["workspacePath"])
    return p, ws / "AI-知识库"


def _seed_kb(kb_root: Path) -> None:
    """在知识库里铺一棵小树：
    AI-知识库/
      接口规范/          （空目录）
      测试经验/
        经验.md
        附件/
      README.md
      .hidden/           （隐藏目录，不应出现在树里）
    """
    kb_root.mkdir(parents=True, exist_ok=True)
    (kb_root / "接口规范").mkdir(exist_ok=True)
    (kb_root / "测试经验" / "附件").mkdir(parents=True, exist_ok=True)
    (kb_root / "测试经验" / "经验.md").write_text("经验内容", encoding="utf-8")
    (kb_root / "README.md").write_text("说明", encoding="utf-8")
    (kb_root / ".hidden").mkdir(exist_ok=True)
    (kb_root / ".dotfile").write_text("隐藏", encoding="utf-8")


def _touch(kb_root: Path, name: str, content: bytes = b"x") -> Path:
    """在知识库根下放一个文件（知识库根是懒创建的，这里先建出来）"""
    kb_root.mkdir(parents=True, exist_ok=True)
    p = kb_root / name
    p.write_bytes(content)
    return p


# ============================================================
# 文件夹树
# ============================================================

def test_tree_contains_only_dirs(client, auth_header, tmp_path, monkeypatch):
    """树里只含文件夹，不含文件；隐藏项被过滤"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "树项目A")
    _seed_kb(kb)

    r = client.get("/api/knowledge/tree", headers=auth_header, params={"projectId": p["id"]})
    assert r.json()["ok"] is True, r.json()
    data = r.json()["data"]
    assert data["root"].endswith("AI-知识库")

    names = [n["name"] for n in data["nodes"]]
    assert "接口规范" in names
    assert "测试经验" in names
    # 文件不进树
    assert "README.md" not in names
    # 隐藏项被过滤
    assert ".hidden" not in names
    assert ".dotfile" not in names

    # 全库统计：文件夹 3 个（接口规范 / 测试经验 / 附件），文件 2 个（经验.md / README.md）
    assert data["totalDirs"] == 3
    assert data["totalFiles"] == 2


def test_tree_is_recursive(client, auth_header, tmp_path, monkeypatch):
    """树递归到子目录"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "树项目B")
    _seed_kb(kb)

    r = client.get("/api/knowledge/tree", headers=auth_header, params={"projectId": p["id"]})
    nodes = r.json()["data"]["nodes"]
    exp = next(n for n in nodes if n["name"] == "测试经验")
    assert exp["type"] == "dir"
    assert exp["path"] == "测试经验"
    child_names = [c["name"] for c in exp["children"]]
    assert child_names == ["附件"]


def test_tree_empty_when_no_kb_dir(client, auth_header, tmp_path, monkeypatch):
    """知识库目录还没建时，树为空（且访问后自动创建）"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "树项目C")
    # 新项目创建时会自动初始化标准目录（含知识库），这里不假设目录还不存在

    r = client.get("/api/knowledge/tree", headers=auth_header, params={"projectId": p["id"]})
    assert r.json()["ok"] is True
    assert r.json()["data"]["nodes"] == []
    # 访问后保证根目录存在
    assert kb.exists()


def test_tree_requires_token(client):
    r = client.get("/api/knowledge/tree", params={"projectId": "x"})
    assert r.json()["ok"] is False
    assert r.status_code == 401


# ============================================================
# 列目录
# ============================================================

def test_list_dirs_before_files(client, auth_header, tmp_path, monkeypatch):
    """右侧列表：目录在前、文件在后"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "列表项目A")
    _seed_kb(kb)

    r = client.get(
        "/api/knowledge/list",
        headers=auth_header,
        params={"projectId": p["id"], "path": ""},
    )
    assert r.json()["ok"] is True, r.json()
    data = r.json()["data"]
    assert data["path"] == ""
    dir_names = [d["name"] for d in data["dirs"]]
    file_names = [f["name"] for f in data["files"]]
    assert dir_names == ["接口规范", "测试经验"]
    assert file_names == ["README.md"]
    # 文件字段
    readme = data["files"][0]
    assert readme["type"] == "file"
    assert readme["extension"] == "md"
    assert readme["size"] > 0
    assert readme["modifiedAt"] > 0


def test_list_subdirectory(client, auth_header, tmp_path, monkeypatch):
    """进入子目录后列的是子目录的内容"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "列表项目B")
    _seed_kb(kb)

    r = client.get(
        "/api/knowledge/list",
        headers=auth_header,
        params={"projectId": p["id"], "path": "测试经验"},
    )
    data = r.json()["data"]
    assert data["path"] == "测试经验"
    assert [d["name"] for d in data["dirs"]] == ["附件"]
    assert [f["name"] for f in data["files"]] == ["经验.md"]
    assert data["files"][0]["path"] == "测试经验/经验.md"


def test_list_rejects_traversal(client, auth_header, tmp_path, monkeypatch):
    """路径穿越 → 业务失败"""
    p, _kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "列表穿越项目")
    r = client.get(
        "/api/knowledge/list",
        headers=auth_header,
        params={"projectId": p["id"], "path": "../../"},
    )
    assert r.json()["ok"] is False
    assert "非法" in r.json()["message"] or "穿越" in r.json()["message"]


def test_list_missing_dir(client, auth_header, tmp_path, monkeypatch):
    """目录不存在 → 业务失败"""
    p, _kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "列表缺失项目")
    r = client.get(
        "/api/knowledge/list",
        headers=auth_header,
        params={"projectId": p["id"], "path": "不存在的目录"},
    )
    assert r.json()["ok"] is False


def test_list_requires_token(client):
    r = client.get("/api/knowledge/list", params={"projectId": "x"})
    assert r.status_code == 401


# ============================================================
# 全库搜索
# ============================================================

def test_search_matches_file_name(client, auth_header, tmp_path, monkeypatch):
    """按文件名搜到文档，带上它所在的目录（dirPath）"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "搜索项目A")
    _seed_kb(kb)

    r = client.get(
        "/api/knowledge/search",
        headers=auth_header,
        params={"projectId": p["id"], "keyword": "经验"},
    )
    assert r.json()["ok"] is True, r.json()
    data = r.json()["data"]
    assert data["keyword"] == "经验"
    assert data["truncated"] is False
    assert len(data["files"]) == 1
    f = data["files"][0]
    assert f["name"] == "经验.md"
    assert f["path"] == "测试经验/经验.md"
    assert f["dirPath"] == "测试经验"
    assert f["type"] == "file"


def test_search_is_case_insensitive(client, auth_header, tmp_path, monkeypatch):
    """搜索不区分大小写"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "搜索项目B")
    _seed_kb(kb)

    r = client.get(
        "/api/knowledge/search",
        headers=auth_header,
        params={"projectId": p["id"], "keyword": "readme"},
    )
    names = [f["name"] for f in r.json()["data"]["files"]]
    assert "README.md" in names


def test_search_only_matches_files_not_dirs(client, auth_header, tmp_path, monkeypatch):
    """文件夹名不参与匹配（只搜文件）"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "搜索项目C")
    _seed_kb(kb)

    r = client.get(
        "/api/knowledge/search",
        headers=auth_header,
        params={"projectId": p["id"], "keyword": "接口规范"},
    )
    assert r.json()["ok"] is True
    assert r.json()["data"]["files"] == []


def test_search_empty_keyword_returns_empty(client, auth_header, tmp_path, monkeypatch):
    """空关键词 → 空结果（不算错误）"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "搜索项目D")
    _seed_kb(kb)

    r = client.get(
        "/api/knowledge/search",
        headers=auth_header,
        params={"projectId": p["id"], "keyword": ""},
    )
    assert r.json()["ok"] is True
    data = r.json()["data"]
    assert data["keyword"] == ""
    assert data["files"] == []
    assert data["truncated"] is False


def test_search_no_match_returns_empty(client, auth_header, tmp_path, monkeypatch):
    """搜不到 → 空结果"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "搜索项目E")
    _seed_kb(kb)

    r = client.get(
        "/api/knowledge/search",
        headers=auth_header,
        params={"projectId": p["id"], "keyword": "压根不存在的关键词"},
    )
    assert r.json()["ok"] is True
    assert r.json()["data"]["files"] == []


def test_search_finds_files_in_root_and_nested(client, auth_header, tmp_path, monkeypatch):
    """根目录和子目录的文件都能搜到"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "搜索项目F")
    _seed_kb(kb)

    r = client.get(
        "/api/knowledge/search",
        headers=auth_header,
        params={"projectId": p["id"], "keyword": ".md"},
    )
    paths = {f["path"]: f["dirPath"] for f in r.json()["data"]["files"]}
    assert "README.md" in paths
    assert paths["README.md"] == ""          # 根目录
    assert "测试经验/经验.md" in paths
    assert paths["测试经验/经验.md"] == "测试经验"


def test_search_requires_token(client):
    r = client.get("/api/knowledge/search", params={"projectId": "x", "keyword": "a"})
    assert r.json()["ok"] is False
    assert r.status_code == 401


# ============================================================
# 新建文件夹
# ============================================================

def test_mkdir_success(client, auth_header, tmp_path, monkeypatch):
    """在知识库根目录下新建子文件夹"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "建目录项目A")
    r = client.post(
        "/api/knowledge/mkdir",
        headers=auth_header,
        params={"projectId": p["id"]},
        json={"parent_path": "", "folder_name": "接口文档"},
    )
    assert r.json()["ok"] is True, r.json()
    data = r.json()["data"]
    assert data["name"] == "接口文档"
    assert data["type"] == "dir"
    assert data["path"] == "接口文档"
    # 真实落盘
    assert (kb / "接口文档").is_dir()


def test_mkdir_in_subdir(client, auth_header, tmp_path, monkeypatch):
    """在子目录下新建文件夹"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "建目录项目B")
    (kb / "父目录").mkdir(parents=True, exist_ok=True)
    r = client.post(
        "/api/knowledge/mkdir",
        headers=auth_header,
        params={"projectId": p["id"]},
        json={"parent_path": "父目录", "folder_name": "子目录"},
    )
    assert r.json()["ok"] is True, r.json()
    assert r.json()["data"]["path"] == "父目录/子目录"
    assert (kb / "父目录" / "子目录").is_dir()


def test_mkdir_duplicate(client, auth_header, tmp_path, monkeypatch):
    """同名冲突 → 业务失败"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "建目录项目C")
    (kb / "重名").mkdir(parents=True, exist_ok=True)
    r = client.post(
        "/api/knowledge/mkdir",
        headers=auth_header,
        params={"projectId": p["id"]},
        json={"parent_path": "", "folder_name": "重名"},
    )
    assert r.json()["ok"] is False
    assert "已存在" in r.json()["message"]


def test_mkdir_invalid_name(client, auth_header, tmp_path, monkeypatch):
    """名称含非法字符 → 业务失败"""
    p, _kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "建目录项目D")
    r = client.post(
        "/api/knowledge/mkdir",
        headers=auth_header,
        params={"projectId": p["id"]},
        json={"parent_path": "", "folder_name": "bad/name"},
    )
    assert r.json()["ok"] is False


def test_mkdir_empty_name(client, auth_header, tmp_path, monkeypatch):
    """名称为空 → 业务失败"""
    p, _kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "建目录项目E")
    r = client.post(
        "/api/knowledge/mkdir",
        headers=auth_header,
        params={"projectId": p["id"]},
        json={"parent_path": "", "folder_name": ""},
    )
    assert r.json()["ok"] is False


def test_mkdir_parent_missing(client, auth_header, tmp_path, monkeypatch):
    """父目录不存在 → 业务失败"""
    p, _kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "建目录项目F")
    r = client.post(
        "/api/knowledge/mkdir",
        headers=auth_header,
        params={"projectId": p["id"]},
        json={"parent_path": "不存在的目录", "folder_name": "X"},
    )
    assert r.json()["ok"] is False


def test_mkdir_requires_token(client, auth_header, tmp_path, monkeypatch):
    p, _kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "建目录项目G")
    r = client.post(
        "/api/knowledge/mkdir",
        params={"projectId": p["id"]},
        json={"parent_path": "", "folder_name": "X"},
    )
    assert r.json()["ok"] is False
    assert r.status_code == 401


# ============================================================
# 上传文档
# ============================================================

def test_upload_single(client, auth_header, tmp_path, monkeypatch):
    """上传单个文件到知识库根目录"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "上传项目A")
    r = client.post(
        "/api/knowledge/upload",
        headers=auth_header,
        params={"projectId": p["id"]},
        data={"path": ""},
        files={"files": ("需求说明.md", b"# hello upload", "text/markdown")},
    )
    assert r.json()["ok"] is True, r.json()
    assert r.json()["data"]["count"] == 1
    assert (kb / "需求说明.md").read_bytes() == b"# hello upload"


def test_upload_multiple(client, auth_header, tmp_path, monkeypatch):
    """上传多个文件到子目录"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "上传项目B")
    (kb / "资料").mkdir(parents=True, exist_ok=True)
    r = client.post(
        "/api/knowledge/upload",
        headers=auth_header,
        params={"projectId": p["id"]},
        data={"path": "资料"},
        files=[
            ("files", ("a.txt", b"AAA", "text/plain")),
            ("files", ("b.txt", b"BBB", "text/plain")),
        ],
    )
    assert r.json()["ok"] is True, r.json()
    assert r.json()["data"]["count"] == 2
    assert (kb / "资料" / "a.txt").read_bytes() == b"AAA"
    assert (kb / "资料" / "b.txt").read_bytes() == b"BBB"


def test_upload_conflict_no_overwrite(client, auth_header, tmp_path, monkeypatch):
    """同名默认拒绝"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "上传项目C")
    _touch(kb, "dup.txt", b"old")
    r = client.post(
        "/api/knowledge/upload",
        headers=auth_header,
        params={"projectId": p["id"]},
        data={"path": ""},
        files={"files": ("dup.txt", b"new", "text/plain")},
    )
    assert r.json()["ok"] is False
    assert "已存在" in r.json()["message"]
    assert (kb / "dup.txt").read_bytes() == b"old"


def test_upload_conflict_overwrite_true(client, auth_header, tmp_path, monkeypatch):
    """overwrite=true 时覆盖"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "上传项目D")
    _touch(kb, "dup.txt", b"old")
    r = client.post(
        "/api/knowledge/upload",
        headers=auth_header,
        params={"projectId": p["id"]},
        data={"path": "", "overwrite": "true"},
        files={"files": ("dup.txt", b"new", "text/plain")},
    )
    assert r.json()["ok"] is True, r.json()
    assert (kb / "dup.txt").read_bytes() == b"new"


def test_upload_invalid_filename(client, auth_header, tmp_path, monkeypatch):
    """文件名含非法字符 → 业务失败"""
    p, _kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "上传项目E")
    r = client.post(
        "/api/knowledge/upload",
        headers=auth_header,
        params={"projectId": p["id"]},
        data={"path": ""},
        files={"files": ("bad:name.txt", b"x", "text/plain")},
    )
    assert r.json()["ok"] is False


def test_upload_too_large(client, auth_header, tmp_path, monkeypatch):
    """单文件超 20MB → 业务失败"""
    p, _kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "上传项目F")
    big = b"a" * (21 * 1024 * 1024)
    r = client.post(
        "/api/knowledge/upload",
        headers=auth_header,
        params={"projectId": p["id"]},
        data={"path": ""},
        files={"files": ("big.bin", big, "application/octet-stream")},
    )
    assert r.json()["ok"] is False
    assert "过大" in r.json()["message"]


def test_upload_requires_token(client, auth_header, tmp_path, monkeypatch):
    p, _kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "上传项目G")
    r = client.post(
        "/api/knowledge/upload",
        params={"projectId": p["id"]},
        data={"path": ""},
        files={"files": ("a.txt", b"x", "text/plain")},
    )
    assert r.json()["ok"] is False
    assert r.status_code == 401


# ============================================================
# 删除
# ============================================================

def test_delete_file(client, auth_header, tmp_path, monkeypatch):
    """删除文件"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "删除项目A")
    _touch(kb, "del.txt")
    r = client.delete(
        "/api/knowledge/entry",
        headers=auth_header,
        params={"projectId": p["id"], "path": "del.txt"},
    )
    assert r.json()["ok"] is True, r.json()
    assert not (kb / "del.txt").exists()


def test_delete_empty_dir(client, auth_header, tmp_path, monkeypatch):
    """删除空文件夹"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "删除项目B")
    (kb / "可删空").mkdir(parents=True, exist_ok=True)
    r = client.delete(
        "/api/knowledge/entry",
        headers=auth_header,
        params={"projectId": p["id"], "path": "可删空"},
    )
    assert r.json()["ok"] is True, r.json()
    assert not (kb / "可删空").exists()


def test_delete_non_empty_dir_blocked(client, auth_header, tmp_path, monkeypatch):
    """非空文件夹 → 业务失败（不做递归删除）"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "删除项目C")
    d = kb / "非空"
    d.mkdir(parents=True, exist_ok=True)
    (d / "file.txt").write_text("x", encoding="utf-8")
    r = client.delete(
        "/api/knowledge/entry",
        headers=auth_header,
        params={"projectId": p["id"], "path": "非空"},
    )
    assert r.json()["ok"] is False
    assert "非空" in r.json()["message"]
    assert (d / "file.txt").exists()


def test_delete_kb_root_blocked(client, auth_header, tmp_path, monkeypatch):
    """知识库根目录本身不可删除"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "删除项目D")
    kb.mkdir(parents=True, exist_ok=True)
    r = client.delete(
        "/api/knowledge/entry",
        headers=auth_header,
        params={"projectId": p["id"], "path": ""},
    )
    assert r.json()["ok"] is False
    assert kb.exists()


def test_delete_not_found(client, auth_header, tmp_path, monkeypatch):
    """目标不存在 → 业务失败"""
    p, _kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "删除项目E")
    r = client.delete(
        "/api/knowledge/entry",
        headers=auth_header,
        params={"projectId": p["id"], "path": "不存在.txt"},
    )
    assert r.json()["ok"] is False


def test_delete_rejects_traversal(client, auth_header, tmp_path, monkeypatch):
    """路径穿越 → 业务失败"""
    p, _kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "删除穿越项目")
    r = client.delete(
        "/api/knowledge/entry",
        headers=auth_header,
        params={"projectId": p["id"], "path": "../outside.txt"},
    )
    assert r.json()["ok"] is False


def test_delete_requires_token(client, auth_header, tmp_path, monkeypatch):
    p, _kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "删除项目F")
    r = client.delete(
        "/api/knowledge/entry",
        params={"projectId": p["id"], "path": "x.txt"},
    )
    assert r.json()["ok"] is False
    assert r.status_code == 401


# ============================================================
# 端到端：建文件夹 → 上传 → 列表 → 进子目录
# ============================================================

def test_end_to_end_flow(client, auth_header, tmp_path, monkeypatch):
    """建文件夹 → 上传文档 → 列表能看到 → 进子目录也正常"""
    p, kb = _kb_project(client, auth_header, tmp_path, monkeypatch, "端到端项目")

    # 1. 新建文件夹
    r = client.post(
        "/api/knowledge/mkdir",
        headers=auth_header,
        params={"projectId": p["id"]},
        json={"parent_path": "", "folder_name": "测试文档"},
    )
    assert r.json()["ok"] is True, r.json()

    # 2. 上传文档到该文件夹
    r = client.post(
        "/api/knowledge/upload",
        headers=auth_header,
        params={"projectId": p["id"]},
        data={"path": "测试文档"},
        files={"files": ("用例规范.md", b"content", "text/markdown")},
    )
    assert r.json()["ok"] is True, r.json()
    assert (kb / "测试文档" / "用例规范.md").exists()

    # 3. 根目录列表能看到文件夹
    r = client.get(
        "/api/knowledge/list",
        headers=auth_header,
        params={"projectId": p["id"], "path": ""},
    )
    dirs = r.json()["data"]["dirs"]
    assert [d["name"] for d in dirs] == ["测试文档"]

    # 4. 左侧树能看到
    r = client.get("/api/knowledge/tree", headers=auth_header, params={"projectId": p["id"]})
    assert [n["name"] for n in r.json()["data"]["nodes"]] == ["测试文档"]

    # 5. 进子目录 → 列表里能看到文件
    r = client.get(
        "/api/knowledge/list",
        headers=auth_header,
        params={"projectId": p["id"], "path": "测试文档"},
    )
    data = r.json()["data"]
    assert data["path"] == "测试文档"
    assert [f["name"] for f in data["files"]] == ["用例规范.md"]
    assert data["files"][0]["size"] == len(b"content")

    # 6. 删除文件 → 列表里没了
    r = client.delete(
        "/api/knowledge/entry",
        headers=auth_header,
        params={"projectId": p["id"], "path": "测试文档/用例规范.md"},
    )
    assert r.json()["ok"] is True, r.json()
    r = client.get(
        "/api/knowledge/list",
        headers=auth_header,
        params={"projectId": p["id"], "path": "测试文档"},
    )
    assert r.json()["data"]["files"] == []
