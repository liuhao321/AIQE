"""workspace 模块测试

- 预置目录列表
- 默认工作空间根目录配置
- 创建项目时自动初始化预置目录
- 手动 init 接口
- 扫描接口（含 1 级 + 2 级 + 空目录）
- 递归文件树接口（含路径安全校验、隐藏文件过滤、排序）
- 文件读取接口
"""
import os
from pathlib import Path

import pytest
from sqlalchemy import text

from app.config import settings
from app.db.session import SessionLocal
from app.modules.workspace.presets import PRESET_FOLDERS, get_preset_folders


# ---------- 预置目录 ----------
def test_preset_folders_not_empty():
    """预置目录至少 1 项"""
    folders = get_preset_folders()
    assert len(folders) >= 1
    # 至少包含一些关键项
    assert "AI-测试用例" in folders
    assert "AI-自动化测试用例" in folders


def test_preset_folders_match_constant():
    assert get_preset_folders() == PRESET_FOLDERS


# ---------- 工作空间根目录 ----------
def test_workspace_root_resolved():
    """WORKSPACE_ROOT 解析后是绝对路径"""
    root = settings.workspace_root_path
    assert root.is_absolute()
    # 默认应包含 .aiqe_data
    assert ".aiqe_data" in str(root) or os.path.expanduser(settings.WORKSPACE_ROOT) in str(root)


# ---------- 创建项目自动初始化 ----------
def test_create_project_initializes_presets(client, auth_header, tmp_path, monkeypatch):
    """新建项目时，预置目录应自动创建在工作空间下"""
    # 把工作空间根目录重定向到 tmp_path
    fake_root = tmp_path / "aiqe_test_workspace"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))

    r = client.post("/api/projects", headers=auth_header, json={"name": "工作空间测试项目"})
    assert r.json()["ok"] is True, r.json()
    p = r.json()["data"]
    ws_path = Path(p["workspacePath"])
    assert ws_path.exists()
    assert ws_path.parent == settings.workspace_root_path

    # 所有预置目录应已建立
    for folder in get_preset_folders():
        assert (ws_path / folder).exists(), f"预置目录 {folder} 未创建"


def test_explicit_workspace_is_rejected(client, auth_header, tmp_path):
    custom = tmp_path / "my_custom_workspace"
    r = client.post("/api/projects", headers=auth_header, json={
        "name": "custom", "workspace_path": str(custom),
    })
    assert not r.json().get("ok")
    assert not custom.exists()


def _create_project(client, auth_header, name):
    payload = {"name": name}
    r = client.post("/api/projects", headers=auth_header, json=payload)
    assert r.json()["ok"] is True, r.json()
    return r.json()["data"]


def test_scan_after_init(client, auth_header, tmp_path, monkeypatch):
    """创建项目后扫描：返回所有预置目录（1 级），2 级为空"""
    fake_root = tmp_path / "aiqe_scan_test"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))

    p = _create_project(client, auth_header, "扫描测试A")
    r = client.get(f"/api/workspaces/{p['id']}/scan", headers=auth_header)
    assert r.json()["ok"] is True
    data = r.json()["data"]
    assert data["exists"] is True
    names = [d["name"] for d in data["firstLevel"]]
    assert set(names) == set(get_preset_folders())
    # 1 级目录下没二级 → children 为空
    for d in data["firstLevel"]:
        assert d["children"] == []


def test_scan_with_second_level(client, auth_header, tmp_path, monkeypatch):
    """扫描会返回 2 级目录"""
    fake_root = tmp_path / "aiqe_scan2"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))

    p = _create_project(client, auth_header, "扫描二级")
    # 在 AI-测试用例 下手动建子目录
    ws = Path(p["workspacePath"])
    target = ws / "AI-测试用例"
    sub1 = target / "正常用例"
    sub2 = target / "异常用例"
    sub1.mkdir()
    sub2.mkdir()
    # 在根目录放一个文件，扫描时应该忽略
    (ws / "README.txt").write_text("ignore me")

    r = client.get(f"/api/workspaces/{p['id']}/scan", headers=auth_header)
    data = r.json()["data"]
    test_case_entry = next(d for d in data["firstLevel"] if d["name"] == "AI-测试用例")
    child_names = [c["name"] for c in test_case_entry["children"]]
    assert "正常用例" in child_names
    assert "异常用例" in child_names


def test_scan_when_workspace_missing(client, auth_header, tmp_path):
    """项目工作空间目录被删除后，扫描返回 exists=False 且 firstLevel=[]"""
    p = _create_project(client, auth_header, "目录缺失测试")
    ws = Path(p["workspacePath"])
    assert ws.exists()  # 创建后确认存在
    # 手动删除整个目录（模拟用户在文件系统层移除）
    import shutil
    shutil.rmtree(ws)
    assert not ws.exists()

    r = client.get(f"/api/workspaces/{p['id']}/scan", headers=auth_header)
    data = r.json()["data"]
    assert data["exists"] is False
    assert data["firstLevel"] == []


def test_scan_project_not_found(client, auth_header):
    r = client.get("/api/workspaces/nonexist/scan", headers=auth_header)
    assert r.json()["ok"] is False
    assert r.status_code == 404


# ---------- 手动 init ----------
def test_manual_init_creates_missing(client, auth_header, tmp_path, monkeypatch):
    """手动 init：已存在目录跳过；缺失目录补齐"""
    fake_root = tmp_path / "aiqe_init"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))

    p = _create_project(client, auth_header, "手动初始化项目")
    # 删除 2 个预置目录
    ws = Path(p["workspacePath"])
    targets = [ws / "AI-测试用例", ws / "AI-环境变量"]
    for t in targets:
        if t.exists():
            t.rmdir()
    assert not (ws / "AI-测试用例").exists()

    r = client.post(f"/api/workspaces/{p['id']}/init", headers=auth_header)
    assert r.json()["ok"] is True
    data = r.json()["data"]
    assert "AI-测试用例" in data["created"]
    assert "AI-环境变量" in data["created"]
    # 已存在的不会出现在 created
    assert "AI-信息采集" not in data["created"]
    assert data["total"] == len(get_preset_folders())


def test_manual_init_no_workspace_path(client, auth_header):
    """项目无 workspace_path → 手动 init 失败"""
    db = SessionLocal()
    try:
        db.execute(text("DELETE FROM projects"))
        db.execute(text(
            "INSERT INTO projects (id, name, workspace_path, is_active, is_default, is_deleted, created_at, updated_at) "
            "VALUES ('p_no_ws', '无目录项目', NULL, 1, 0, 0, 1000, 1000)"
        ))
        db.commit()
    finally:
        db.close()
    r = client.post("/api/workspaces/p_no_ws/init", headers=auth_header)
    assert r.json()["ok"] is False


# ---------- 辅助接口 ----------
def test_get_workspace_root(client, auth_header):
    r = client.get("/api/workspaces/root", headers=auth_header)
    assert r.json()["ok"] is True
    assert "root" in r.json()["data"]


def test_get_presets(client, auth_header):
    r = client.get("/api/workspaces/presets", headers=auth_header)
    assert r.json()["ok"] is True
    assert set(r.json()["data"]["presets"]) == set(get_preset_folders())


# ---------- 鉴权 ----------
def test_scan_requires_token(client):
    r = client.get("/api/workspaces/anything/scan")
    assert r.json()["ok"] is False
    assert r.status_code == 401


def test_root_requires_token(client):
    r = client.get("/api/workspaces/root")
    assert r.status_code == 401


def test_presets_requires_token(client):
    r = client.get("/api/workspaces/presets")
    assert r.status_code == 401


def test_init_requires_token(client):
    r = client.post("/api/workspaces/anything/init")
    assert r.status_code == 401


# ============================================================
# 文件树（递归）+ 读文件
# ============================================================

def _build_tree_test_fixture(ws_root: Path):
    """在工作空间下构造一个真实的小型目录树：

    AI-测试用例/
      正常用例/
        login.txt
        异常子目录/
          err.txt
      异常用例/
        crash.json
    AI-环境变量/
      env.yaml
    .hidden/
      secret.txt          # 不应出现
    README.md             # 不应出现
    """
    ws = ws_root
    ws.mkdir(parents=True, exist_ok=True)

    # AI-测试用例/正常用例
    normal = ws / "AI-测试用例" / "正常用例"
    normal.mkdir(parents=True, exist_ok=True)
    (normal / "login.txt").write_text("hello", encoding="utf-8")
    err_dir = normal / "异常子目录"
    err_dir.mkdir(exist_ok=True)
    (err_dir / "err.txt").write_text("oops", encoding="utf-8")

    # AI-测试用例/异常用例
    crash = ws / "AI-测试用例" / "异常用例"
    crash.mkdir(exist_ok=True)
    (crash / "crash.json").write_text('{"k":1}', encoding="utf-8")

    # AI-环境变量
    env = ws / "AI-环境变量"
    env.mkdir(exist_ok=True)
    (env / "env.yaml").write_text("k: v", encoding="utf-8")

    # 隐藏目录 + 隐藏文件
    hidden = ws / ".hidden"
    hidden.mkdir(exist_ok=True)
    (hidden / "secret.txt").write_text("no", encoding="utf-8")
    (ws / ".dotfile").write_text("hidden", encoding="utf-8")

    # 顶层文件
    (ws / "README.md").write_text("# readme", encoding="utf-8")

    return ws


def test_file_tree_returns_dirs_and_files(client, auth_header, tmp_path, monkeypatch):
    """递归文件树：包含 dir + file，extension、parentPath 正确"""
    fake_root = tmp_path / "aiqe_tree"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))
    p = _create_project(client, auth_header, "树形项目A")
    ws = _build_tree_test_fixture(Path(p["workspacePath"]))

    r = client.get(f"/api/workspaces/{p['id']}/tree", headers=auth_header)
    assert r.json()["ok"] is True, r.json()
    data = r.json()["data"]
    assert data["workspacePath"] == str(ws)
    assert data["path"] == ""

    names = [n["name"] for n in data["nodes"]]
    # 隐藏项不出现在 1 级
    assert ".hidden" not in names
    assert ".dotfile" not in names
    # 业务目录都在
    assert "AI-测试用例" in names
    assert "AI-环境变量" in names
    assert "README.md" in names

    # 取 AI-测试用例 子树验证递归
    test_case = next(n for n in data["nodes"] if n["name"] == "AI-测试用例")
    assert test_case["type"] == "dir"
    assert test_case["extension"] == ""
    assert test_case["parentPath"] == ""

    sub_names = [c["name"] for c in test_case["children"]]
    assert set(sub_names) == {"正常用例", "异常用例"}

    # 进入"正常用例"再看：应有 1 个文件 + 1 个子目录
    normal_dir = next(c for c in test_case["children"] if c["name"] == "正常用例")
    assert normal_dir["type"] == "dir"
    assert normal_dir["parentPath"] == "AI-测试用例"
    items = normal_dir["children"]
    # 目录在前
    dir_names = [x["name"] for x in items if x["type"] == "dir"]
    file_names = [x["name"] for x in items if x["type"] == "file"]
    assert "异常子目录" in dir_names
    assert "login.txt" in file_names
    # 排序：目录位置 < 文件位置
    if items and items[0]["type"] != "dir":
        pytest.fail("排序失败：目录应排在文件之前")

    # file 节点字段
    login_file = next(x for x in items if x["name"] == "login.txt")
    assert login_file["type"] == "file"
    assert login_file["extension"] == "txt"
    assert login_file["parentPath"] == "AI-测试用例/正常用例"
    assert login_file["children"] == []


def test_file_tree_subpath(client, auth_header, tmp_path, monkeypatch):
    """用 path 参数指定子目录时，只返回该子树"""
    fake_root = tmp_path / "aiqe_tree_sub"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))
    p = _create_project(client, auth_header, "子路径项目")
    ws = _build_tree_test_fixture(Path(p["workspacePath"]))

    r = client.get(
        f"/api/workspaces/{p['id']}/tree",
        params={"path": "AI-测试用例/正常用例"},
        headers=auth_header,
    )
    data = r.json()["data"]
    assert data["path"] == "AI-测试用例/正常用例"
    names = [n["name"] for n in data["nodes"]]
    # 应包含目录 + 文件，隐藏过滤
    assert "异常子目录" in names
    assert "login.txt" in names
    assert ".dotfile" not in names


def test_file_tree_filters_hidden(client, auth_header, tmp_path, monkeypatch):
    """以 . 开头的文件/目录不出现在结果里"""
    fake_root = tmp_path / "aiqe_hidden"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))
    p = _create_project(client, auth_header, "隐藏项目")
    ws = _build_tree_test_fixture(Path(p["workspacePath"]))

    r = client.get(f"/api/workspaces/{p['id']}/tree", headers=auth_header)
    data = r.json()["data"]
    # 把所有节点的 name 收集起来，确认无任何 . 开头项
    def walk(nodes):
        for n in nodes:
            yield n["name"]
            yield from walk(n.get("children") or [])
    all_names = list(walk(data["nodes"]))
    assert all(not n.startswith(".") for n in all_names), f"发现隐藏项：{all_names}"


def test_file_tree_rejects_traversal(client, auth_header, tmp_path, monkeypatch):
    """path 包含 .. 时返回业务失败（防止逃逸）"""
    fake_root = tmp_path / "aiqe_trav"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))
    p = _create_project(client, auth_header, "穿越项目")
    ws = _build_tree_test_fixture(Path(p["workspacePath"]))

    # 测试 .. 段
    r = client.get(
        f"/api/workspaces/{p['id']}/tree",
        params={"path": "../"},
        headers=auth_header,
    )
    assert r.json()["ok"] is False
    assert "目录穿越" in r.json()["message"] or "非法" in r.json()["message"]

    # 测试绝对路径
    r2 = client.get(
        f"/api/workspaces/{p['id']}/tree",
        params={"path": "C:/Windows"},
        headers=auth_header,
    )
    assert r2.json()["ok"] is False


def test_file_tree_when_workspace_missing(client, auth_header, tmp_path):
    """项目工作空间目录被删除后，返回业务失败（不能逃逸到 root）"""
    p = _create_project(client, auth_header, "目录没了")
    ws = Path(p["workspacePath"])
    import shutil
    shutil.rmtree(ws)
    r = client.get(f"/api/workspaces/{p['id']}/tree", headers=auth_header)
    assert r.json()["ok"] is False


def test_file_tree_project_not_found(client, auth_header):
    r = client.get("/api/workspaces/nonexist/tree", headers=auth_header)
    assert r.json()["ok"] is False
    assert r.status_code == 404


def test_file_tree_requires_token(client):
    r = client.get("/api/workspaces/anything/tree")
    assert r.json()["ok"] is False
    assert r.status_code == 401


def test_file_tree_depth_limit(client, auth_header, tmp_path, monkeypatch):
    """depth=1 只返回 1 级内容，不再展开子目录"""
    fake_root = tmp_path / "aiqe_depth"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))
    p = _create_project(client, auth_header, "深度项目")
    ws = _build_tree_test_fixture(Path(p["workspacePath"]))

    r = client.get(
        f"/api/workspaces/{p['id']}/tree",
        params={"depth": "1"},
        headers=auth_header,
    )
    data = r.json()["data"]
    # 每个 dir 节点的 children 都应为空（不再展开）
    def assert_no_children(nodes):
        for n in nodes:
            assert n["children"] == [], f"depth=1 时 {n['name']} 不应有 children"
    assert_no_children(data["nodes"])


# ---------- 文件读取 ----------

def test_read_file_text(client, auth_header, tmp_path, monkeypatch):
    """读文本文件：返回 utf-8 内容"""
    fake_root = tmp_path / "aiqe_read"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))
    p = _create_project(client, auth_header, "读文件项目")
    ws = _build_tree_test_fixture(Path(p["workspacePath"]))

    r = client.get(
        f"/api/workspaces/{p['id']}/file",
        params={"path": "AI-测试用例/正常用例/login.txt"},
        headers=auth_header,
    )
    data = r.json()["data"]
    assert data["isText"] is True
    assert data["encoding"] == "utf-8"
    assert data["content"] == "hello"
    assert data["name"] == "login.txt"
    assert data["extension"] == "txt"
    assert data["size"] == 5  # "hello"


def test_read_file_binary(client, auth_header, tmp_path, monkeypatch):
    """读二进制文件：返回 base64 内容"""
    fake_root = tmp_path / "aiqe_bin"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))
    p = _create_project(client, auth_header, "二进制项目")
    ws = Path(p["workspacePath"])
    (ws / "img.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")

    r = client.get(
        f"/api/workspaces/{p['id']}/file",
        params={"path": "img.png"},
        headers=auth_header,
    )
    data = r.json()["data"]
    assert data["isText"] is False
    assert data["encoding"] == "base64"
    assert "extension" in data
    assert data["extension"] == "png"


def test_read_file_large_image_returns_metadata_only(
    client, auth_header, tmp_path, monkeypatch,
):
    """大图（超过文本预览上限）→ 只回元信息，不做 base64（前端改走 /download）"""
    fake_root = tmp_path / "aiqe_bigimg"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))
    p = _create_project(client, auth_header, "大图项目")
    ws = Path(p["workspacePath"])
    # 造一个超过 MAX_FILE_BYTES 的 PNG（只校验大小行为，内容无所谓）
    (ws / "shot.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * (256 * 1024))

    r = client.get(
        f"/api/workspaces/{p['id']}/file",
        params={"path": "shot.png"},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    data = r.json()["data"]
    assert data["extension"] == "png"
    assert data["isText"] is False
    assert data["previewOnly"] is True
    # 关键：不返回 base64 内容（否则响应会被撑大）
    assert data["content"] == ""
    assert data["size"] > 256 * 1024


def test_read_raw_file_returns_image_bytes(
    client, auth_header, tmp_path, monkeypatch,
):
    """/raw 返回原始字节 + 图片 MIME（供前端图片预览）"""
    fake_root = tmp_path / "aiqe_raw"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))
    p = _create_project(client, auth_header, "预览项目")
    ws = Path(p["workspacePath"])
    payload = b"\x89PNG\r\n\x1a\n" + b"0" * 1024
    (ws / "shot.png").write_bytes(payload)

    r = client.get(
        f"/api/workspaces/{p['id']}/raw",
        params={"path": "shot.png"},
        headers=auth_header,
    )
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/png")
    # 关键：返回的是原始字节（不是 zip）
    assert r.content == payload
    assert not r.content.startswith(b"PK")


def test_read_raw_file_rejects_traversal(client, auth_header, tmp_path, monkeypatch):
    """路径穿越 → 业务失败"""
    fake_root = tmp_path / "aiqe_raw_trav"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))
    p = _create_project(client, auth_header, "越界项目")
    ws = Path(p["workspacePath"])
    (ws / "a.txt").write_text("x", encoding="utf-8")

    r = client.get(
        f"/api/workspaces/{p['id']}/raw",
        params={"path": "../../etc/passwd"},
        headers=auth_header,
    )
    assert r.json()["ok"] is False


def test_read_file_rejects_traversal(client, auth_header, tmp_path, monkeypatch):
    """路径穿越 → 业务失败"""
    fake_root = tmp_path / "aiqe_read_trav"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))
    p = _create_project(client, auth_header, "读文件穿越")
    ws = _build_tree_test_fixture(Path(p["workspacePath"]))

    r = client.get(
        f"/api/workspaces/{p['id']}/file",
        params={"path": "../../../etc/passwd"},
        headers=auth_header,
    )
    assert r.json()["ok"] is False


def test_read_file_too_large(client, auth_header, tmp_path, monkeypatch):
    """超过大小上限 → 业务失败"""
    fake_root = tmp_path / "aiqe_big"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))
    p = _create_project(client, auth_header, "大文件项目")
    ws = Path(p["workspacePath"])
    # 写一个 300KB 的文件（> 256KB 上限）
    (ws / "big.txt").write_text("a" * (300 * 1024), encoding="utf-8")

    r = client.get(
        f"/api/workspaces/{p['id']}/file",
        params={"path": "big.txt"},
        headers=auth_header,
    )
    assert r.json()["ok"] is False
    assert "过大" in r.json()["message"]


def test_read_file_not_found(client, auth_header, tmp_path, monkeypatch):
    """文件不存在 → 业务失败"""
    fake_root = tmp_path / "aiqe_miss"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))
    p = _create_project(client, auth_header, "文件缺失项目")
    ws = Path(p["workspacePath"])

    r = client.get(
        f"/api/workspaces/{p['id']}/file",
        params={"path": "nonexistent.txt"},
        headers=auth_header,
    )
    assert r.json()["ok"] is False


def test_read_file_requires_token(client):
    r = client.get("/api/workspaces/anything/file", params={"path": "x"})
    assert r.json()["ok"] is False
    assert r.status_code == 401


# ============================================================
# 文件夹 / 文件 CRUD
# ============================================================

def _ws_for_crud(client, auth_header, tmp_path, monkeypatch, name="CRUD项目"):
    """创建一个项目，把工作空间重定向到 tmp_path/<项目名>，返回 (project, ws_path)"""
    fake_root = tmp_path / "aiqe_crud"
    fake_root.mkdir()
    monkeypatch.setattr(settings, "WORKSPACE_ROOT", str(fake_root))
    p = _create_project(client, auth_header, name)
    return p, Path(p["workspacePath"])


# ---------- mkdir ----------

def test_mkdir_success(client, auth_header, tmp_path, monkeypatch):
    """在 AI-测试用例 下新建一个子目录"""
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    r = client.post(
        f"/api/workspaces/{p['id']}/mkdir",
        headers=auth_header,
        json={"parentPath": "AI-测试用例", "name": "新分组"},
    )
    assert r.json()["ok"] is True, r.json()
    data = r.json()["data"]
    assert data["name"] == "新分组"
    assert data["type"] == "dir"
    assert data["path"] == "AI-测试用例/新分组"
    # 真实落到磁盘
    assert (ws / "AI-测试用例" / "新分组").exists()


def test_mkdir_duplicate(client, auth_header, tmp_path, monkeypatch):
    """同名冲突 → 业务失败"""
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    client.post(
        f"/api/workspaces/{p['id']}/mkdir",
        headers=auth_header,
        json={"parentPath": "AI-测试用例", "name": "冲突"},
    )
    r = client.post(
        f"/api/workspaces/{p['id']}/mkdir",
        headers=auth_header,
        json={"parentPath": "AI-测试用例", "name": "冲突"},
    )
    assert r.json()["ok"] is False
    assert "已存在" in r.json()["message"]


def test_mkdir_invalid_name(client, auth_header, tmp_path, monkeypatch):
    """名称含 / → 业务失败"""
    p, _ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    r = client.post(
        f"/api/workspaces/{p['id']}/mkdir",
        headers=auth_header,
        json={"parentPath": "", "name": "bad/name"},
    )
    assert r.json()["ok"] is False


def test_mkdir_parent_not_found(client, auth_header, tmp_path, monkeypatch):
    """父目录不存在 → 业务失败"""
    p, _ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    r = client.post(
        f"/api/workspaces/{p['id']}/mkdir",
        headers=auth_header,
        json={"parentPath": "不存在的目录", "name": "X"},
    )
    assert r.json()["ok"] is False


def test_mkdir_requires_token(client, auth_header, tmp_path, monkeypatch):
    p, _ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    r = client.post(
        f"/api/workspaces/{p['id']}/mkdir",
        json={"parentPath": "", "name": "X"},
    )
    assert r.json()["ok"] is False
    assert r.status_code == 401


# ---------- create file ----------

def test_create_file_md_default(client, auth_header, tmp_path, monkeypatch):
    """无扩展名 → 自动补 .md 并生成默认内容"""
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    r = client.post(
        f"/api/workspaces/{p['id']}/file",
        headers=auth_header,
        json={"parentPath": "AI-测试用例", "name": "无扩展名"},
    )
    assert r.json()["ok"] is True, r.json()
    data = r.json()["data"]
    assert data["name"] == "无扩展名.md"
    assert data["type"] == "file"
    target = ws / "AI-测试用例" / "无扩展名.md"
    assert target.exists()
    content = target.read_text(encoding="utf-8")
    # 默认模板：含 frontmatter + 一级标题
    assert "convert: none" in content
    assert "# 无扩展名" in content


def test_create_file_with_extension_and_content(client, auth_header, tmp_path, monkeypatch):
    """指定扩展名 + content → 原样写入"""
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    r = client.post(
        f"/api/workspaces/{p['id']}/file",
        headers=auth_header,
        json={"parentPath": "", "name": "a.txt", "content": "hello world"},
    )
    assert r.json()["ok"] is True, r.json()
    assert (ws / "a.txt").read_text(encoding="utf-8") == "hello world"


def test_create_file_duplicate(client, auth_header, tmp_path, monkeypatch):
    """同名冲突 → 业务失败"""
    p, _ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    client.post(
        f"/api/workspaces/{p['id']}/file",
        headers=auth_header,
        json={"parentPath": "", "name": "x.txt", "content": "1"},
    )
    r = client.post(
        f"/api/workspaces/{p['id']}/file",
        headers=auth_header,
        json={"parentPath": "", "name": "x.txt", "content": "2"},
    )
    assert r.json()["ok"] is False
    assert "已存在" in r.json()["message"]


# ---------- rename ----------

def test_rename_file_success(client, auth_header, tmp_path, monkeypatch):
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    # 准备一个文件
    (ws / "old.txt").write_text("x", encoding="utf-8")
    r = client.post(
        f"/api/workspaces/{p['id']}/rename",
        headers=auth_header,
        json={"path": "old.txt", "newName": "new.txt"},
    )
    assert r.json()["ok"] is True, r.json()
    assert not (ws / "old.txt").exists()
    assert (ws / "new.txt").exists()
    assert r.json()["data"]["name"] == "new.txt"


def test_rename_dir_success(client, auth_header, tmp_path, monkeypatch):
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    # 在非预置目录下建一个临时目录用于重命名测试
    (ws / "tmpzone").mkdir()
    (ws / "tmpzone" / "旧名").mkdir()
    r = client.post(
        f"/api/workspaces/{p['id']}/rename",
        headers=auth_header,
        json={"path": "tmpzone/旧名", "newName": "新名"},
    )
    assert r.json()["ok"] is True, r.json()
    assert (ws / "tmpzone" / "新名").exists()


def test_rename_preset_blocked(client, auth_header, tmp_path, monkeypatch):
    """预置文件夹禁止重命名"""
    p, _ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    r = client.post(
        f"/api/workspaces/{p['id']}/rename",
        headers=auth_header,
        json={"path": "AI-测试用例", "newName": "xxx"},
    )
    assert r.json()["ok"] is False
    assert "预置" in r.json()["message"]


def test_rename_under_preset_allowed(client, auth_header, tmp_path, monkeypatch):
    """预置下的子项允许重命名（仅预置根目录本身受保护）"""
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    (ws / "AI-测试用例" / "子项").mkdir()
    r = client.post(
        f"/api/workspaces/{p['id']}/rename",
        headers=auth_header,
        json={"path": "AI-测试用例/子项", "newName": "改名"},
    )
    assert r.json()["ok"] is True, r.json()
    assert (ws / "AI-测试用例" / "改名").exists()


def test_rename_duplicate_target(client, auth_header, tmp_path, monkeypatch):
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    (ws / "a.txt").write_text("1", encoding="utf-8")
    (ws / "b.txt").write_text("2", encoding="utf-8")
    r = client.post(
        f"/api/workspaces/{p['id']}/rename",
        headers=auth_header,
        json={"path": "a.txt", "newName": "b.txt"},
    )
    assert r.json()["ok"] is False


# ---------- move ----------

def test_move_file_success(client, auth_header, tmp_path, monkeypatch):
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    (ws / "src.txt").write_text("x", encoding="utf-8")
    r = client.post(
        f"/api/workspaces/{p['id']}/move",
        headers=auth_header,
        json={"path": "src.txt", "targetDir": "AI-测试用例"},
    )
    assert r.json()["ok"] is True, r.json()
    assert not (ws / "src.txt").exists()
    assert (ws / "AI-测试用例" / "src.txt").exists()
    assert r.json()["data"]["path"] == "AI-测试用例/src.txt"


def test_move_preset_blocked(client, auth_header, tmp_path, monkeypatch):
    """预置文件夹禁止移出"""
    p, _ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    r = client.post(
        f"/api/workspaces/{p['id']}/move",
        headers=auth_header,
        json={"path": "AI-测试用例", "targetDir": ""},
    )
    assert r.json()["ok"] is False
    assert "预置" in r.json()["message"]


def test_move_into_self_blocked(client, auth_header, tmp_path, monkeypatch):
    """不能把目录移到自己内部"""
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    outer = ws / "外层"
    outer.mkdir()
    inner = outer / "内层"
    inner.mkdir()
    r = client.post(
        f"/api/workspaces/{p['id']}/move",
        headers=auth_header,
        json={"path": "外层", "targetDir": "外层/内层"},
    )
    assert r.json()["ok"] is False
    # 磁盘状态没变
    assert outer.exists() and inner.exists()


def test_move_conflict(client, auth_header, tmp_path, monkeypatch):
    """目标已有同名 → 失败"""
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    (ws / "x.txt").write_text("1", encoding="utf-8")
    (ws / "AI-测试用例" / "x.txt").write_text("2", encoding="utf-8")
    r = client.post(
        f"/api/workspaces/{p['id']}/move",
        headers=auth_header,
        json={"path": "x.txt", "targetDir": "AI-测试用例"},
    )
    assert r.json()["ok"] is False


# ---------- delete ----------

def test_delete_file_success(client, auth_header, tmp_path, monkeypatch):
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    (ws / "del.txt").write_text("x", encoding="utf-8")
    r = client.delete(
        f"/api/workspaces/{p['id']}/item",
        headers=auth_header,
        params={"path": "del.txt"},
    )
    assert r.json()["ok"] is True, r.json()
    assert not (ws / "del.txt").exists()


def test_delete_empty_dir_success(client, auth_header, tmp_path, monkeypatch):
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    # 在非预置目录下建一个临时目录
    (ws / "tmpzone").mkdir()
    target = ws / "tmpzone" / "可删空"
    target.mkdir()
    r = client.delete(
        f"/api/workspaces/{p['id']}/item",
        headers=auth_header,
        params={"path": "tmpzone/可删空"},
    )
    assert r.json()["ok"] is True, r.json()
    assert not target.exists()


def test_delete_non_empty_dir_blocked(client, auth_header, tmp_path, monkeypatch):
    """非空目录 → 业务失败（不让递归删除）"""
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    d = ws / "AI-测试用例" / "非空"
    d.mkdir()
    (d / "file.txt").write_text("x", encoding="utf-8")
    r = client.delete(
        f"/api/workspaces/{p['id']}/item",
        headers=auth_header,
        params={"path": "AI-测试用例/非空"},
    )
    assert r.json()["ok"] is False
    assert "非空" in r.json()["message"] or "无法删除" in r.json()["message"]


def test_delete_preset_blocked(client, auth_header, tmp_path, monkeypatch):
    p, _ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    r = client.delete(
        f"/api/workspaces/{p['id']}/item",
        headers=auth_header,
        params={"path": "AI-测试用例"},
    )
    assert r.json()["ok"] is False
    assert "预置" in r.json()["message"]


def test_delete_not_found(client, auth_header, tmp_path, monkeypatch):
    p, _ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    r = client.delete(
        f"/api/workspaces/{p['id']}/item",
        headers=auth_header,
        params={"path": "不存在.txt"},
    )
    assert r.json()["ok"] is False


# ---------- save file ----------

def test_save_file_success(client, auth_header, tmp_path, monkeypatch):
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    (ws / "x.txt").write_text("old", encoding="utf-8")
    r = client.put(
        f"/api/workspaces/{p['id']}/file",
        headers=auth_header,
        json={"path": "x.txt", "content": "new content 中文"},
    )
    assert r.json()["ok"] is True, r.json()
    assert (ws / "x.txt").read_text(encoding="utf-8") == "new content 中文"


def test_save_file_too_large(client, auth_header, tmp_path, monkeypatch):
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    (ws / "big.txt").write_text("a", encoding="utf-8")
    r = client.put(
        f"/api/workspaces/{p['id']}/file",
        headers=auth_header,
        json={"path": "big.txt", "content": "a" * (3 * 1024 * 1024)},
    )
    assert r.json()["ok"] is False


def test_save_file_not_found(client, auth_header, tmp_path, monkeypatch):
    p, _ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    r = client.put(
        f"/api/workspaces/{p['id']}/file",
        headers=auth_header,
        json={"path": "nonexistent.txt", "content": "x"},
    )
    assert r.json()["ok"] is False


# ---------- upload ----------

def test_upload_files_single(client, auth_header, tmp_path, monkeypatch):
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    r = client.post(
        f"/api/workspaces/{p['id']}/upload",
        headers=auth_header,
        data={"parentPath": "AI-测试用例"},
        files={"files": ("upload1.txt", b"hello upload", "text/plain")},
    )
    assert r.json()["ok"] is True, r.json()
    data = r.json()["data"]
    assert data["count"] == 1
    assert (ws / "AI-测试用例" / "upload1.txt").read_bytes() == b"hello upload"


def test_upload_files_multiple(client, auth_header, tmp_path, monkeypatch):
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    r = client.post(
        f"/api/workspaces/{p['id']}/upload",
        headers=auth_header,
        data={"parentPath": ""},
        files=[
            ("files", ("a.txt", b"AAA", "text/plain")),
            ("files", ("b.txt", b"BBB", "text/plain")),
        ],
    )
    assert r.json()["ok"] is True, r.json()
    assert r.json()["data"]["count"] == 2
    assert (ws / "a.txt").read_bytes() == b"AAA"
    assert (ws / "b.txt").read_bytes() == b"BBB"


def test_upload_conflict_no_overwrite(client, auth_header, tmp_path, monkeypatch):
    """默认不覆盖：同名拒绝"""
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    (ws / "dup.txt").write_bytes(b"old")
    r = client.post(
        f"/api/workspaces/{p['id']}/upload",
        headers=auth_header,
        data={"parentPath": ""},
        files={"files": ("dup.txt", b"new", "text/plain")},
    )
    assert r.json()["ok"] is False
    assert "已存在" in r.json()["message"]
    assert (ws / "dup.txt").read_bytes() == b"old"


def test_upload_conflict_overwrite_true(client, auth_header, tmp_path, monkeypatch):
    """overwrite=true 时覆盖"""
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    (ws / "dup.txt").write_bytes(b"old")
    r = client.post(
        f"/api/workspaces/{p['id']}/upload",
        headers=auth_header,
        data={"parentPath": "", "overwrite": "true"},
        files={"files": ("dup.txt", b"new", "text/plain")},
    )
    assert r.json()["ok"] is True, r.json()
    assert (ws / "dup.txt").read_bytes() == b"new"


def test_upload_invalid_name(client, auth_header, tmp_path, monkeypatch):
    """文件名含非法字符 → 业务失败（用冒号：单文件名也校验不过）"""
    p, _ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    r = client.post(
        f"/api/workspaces/{p['id']}/upload",
        headers=auth_header,
        data={"parentPath": ""},
        files={"files": ("bad:name.txt", b"x", "text/plain")},
    )
    assert r.json()["ok"] is False


def test_upload_too_large(client, auth_header, tmp_path, monkeypatch):
    """单文件超 20MB → 业务失败"""
    p, _ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    big = b"a" * (21 * 1024 * 1024)
    r = client.post(
        f"/api/workspaces/{p['id']}/upload",
        headers=auth_header,
        data={"parentPath": ""},
        files={"files": ("big.bin", big, "application/octet-stream")},
    )
    assert r.json()["ok"] is False


def test_upload_requires_token(client, auth_header, tmp_path, monkeypatch):
    p, _ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    r = client.post(
        f"/api/workspaces/{p['id']}/upload",
        data={"parentPath": ""},
        files={"files": ("a.txt", b"x", "text/plain")},
    )
    assert r.json()["ok"] is False
    assert r.status_code == 401


# ---------- download ----------

def test_download_file(client, auth_header, tmp_path, monkeypatch):
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    (ws / "dl.txt").write_bytes(b"download content")
    r = client.get(
        f"/api/workspaces/{p['id']}/download",
        headers=auth_header,
        params={"path": "dl.txt"},
    )
    assert r.status_code == 200
    # 单文件也会被包成 zip（含单文件的 zip）
    assert r.content[:2] == b"PK"
    import zipfile
    from io import BytesIO
    z = zipfile.ZipFile(BytesIO(r.content))
    assert "dl.txt" in z.namelist()
    assert z.read("dl.txt") == b"download content"


def test_download_dir_zip(client, auth_header, tmp_path, monkeypatch):
    """目录 → zip（保留目录结构）"""
    p, ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    # 在非预置目录下建临时目录（预置禁止打包）
    (ws / "tmpzone").mkdir()
    target = ws / "tmpzone" / "zipdir"
    target.mkdir()
    (target / "a.txt").write_bytes(b"A")
    (target / "b.txt").write_bytes(b"B")
    sub = target / "sub"
    sub.mkdir()
    (sub / "c.txt").write_bytes(b"C")
    r = client.get(
        f"/api/workspaces/{p['id']}/download",
        headers=auth_header,
        params={"path": "tmpzone/zipdir"},
    )
    assert r.status_code == 200
    assert r.content[:2] == b"PK"
    import zipfile
    from io import BytesIO
    z = zipfile.ZipFile(BytesIO(r.content))
    names = set(z.namelist())
    assert "a.txt" in names and "b.txt" in names
    assert "sub/c.txt" in names
    assert z.read("a.txt") == b"A"
    assert z.read("sub/c.txt") == b"C"
    # header 中含 filename*
    assert "filename*=" in r.headers.get("content-disposition", "")


def test_download_preset_blocked(client, auth_header, tmp_path, monkeypatch):
    """预置文件夹禁止打包下载"""
    p, _ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    r = client.get(
        f"/api/workspaces/{p['id']}/download",
        headers=auth_header,
        params={"path": "AI-测试用例"},
    )
    assert r.json()["ok"] is False
    assert "预置" in r.json()["message"]


def test_download_not_found(client, auth_header, tmp_path, monkeypatch):
    p, _ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    r = client.get(
        f"/api/workspaces/{p['id']}/download",
        headers=auth_header,
        params={"path": "nope.txt"},
    )
    assert r.json()["ok"] is False


def test_download_requires_token(client, auth_header, tmp_path, monkeypatch):
    p, _ws = _ws_for_crud(client, auth_header, tmp_path, monkeypatch)
    r = client.get(
        f"/api/workspaces/{p['id']}/download",
        params={"path": "x"},
    )
    assert r.status_code == 401