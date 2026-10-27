"""skill_center 模块测试：Skill 的列表 / 新增 / 删除 / 查看 / 上传技能包

覆盖：
- 列表（空 / 有数据）、鉴权
- 新增：目录真的建出来、SKILL.md 带描述、重复名冲突、非法名拒绝
- 删除：整个目录真的删掉、不存在返回 404
- 查看：返回 SKILL.md 原文
- 项目隔离：两个项目各自看到自己的 Skill
- 上传技能包：zip 解压、含多技能、无 SKILL.md 拒绝、非 zip 拒绝、zip-slip 拦截
"""
import io
import zipfile
from pathlib import Path

import pytest

BASE = "/api/skills"


@pytest.fixture
def project(client, auth_header, tmp_path):
    """建一个测试项目，工作空间指向 tmp_path"""
    ws = tmp_path / "ws"
    ws.mkdir()
    r = client.post(
        "/api/projects",
        json={"name": "Skill测试项目", "workspace_path": str(ws)},
        headers=auth_header,
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    return {"id": data["id"], "workspace": ws}


def _skills_dir(project) -> Path:
    return project["workspace"] / ".aiqe" / "skills"


# ---------- 列表 ----------

def test_list_empty(client, auth_header, project):
    r = client.get(BASE, params={"projectId": project["id"]}, headers=auth_header)
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["data"] == []


def test_list_requires_auth(client, project):
    r = client.get(BASE, params={"projectId": project["id"]})
    assert r.status_code == 401
    assert r.json()["ok"] is False


def test_list_requires_project_id(client, auth_header):
    r = client.get(BASE, headers=auth_header)
    assert r.json()["ok"] is False


def test_list_unknown_project_returns_404(client, auth_header):
    r = client.get(BASE, params={"projectId": "not-exist"}, headers=auth_header)
    assert r.status_code == 404
    assert r.json()["ok"] is False


# ---------- 新增 ----------

def test_create_skill_creates_dir_and_skill_md(client, auth_header, project):
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "login-case-gen", "description": "生成登录测试用例", "content": "# 正文"},
        headers=auth_header,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    data = body["data"]
    assert data["name"] == "login-case-gen"
    assert data["description"] == "生成登录测试用例"
    assert data["updatedAt"] > 0
    assert data["hasSkillFile"] is True
    assert data["path"] == ".aiqe/skills/login-case-gen"

    # 目录真的出现了
    skill_dir = _skills_dir(project) / "login-case-gen"
    assert skill_dir.is_dir()
    md = skill_dir / "SKILL.md"
    assert md.is_file()

    # SKILL.md 带描述
    text = md.read_text(encoding="utf-8")
    assert text.startswith("---")
    assert "name: login-case-gen" in text
    assert "description: 生成登录测试用例" in text
    assert "# 正文" in text


def test_create_skill_appears_in_list(client, auth_header, project):
    client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "skill-a", "description": "A", "content": ""},
        headers=auth_header,
    )
    r = client.get(BASE, params={"projectId": project["id"]}, headers=auth_header)
    items = r.json()["data"]
    assert len(items) == 1
    assert items[0]["name"] == "skill-a"


def test_create_skill_duplicate_name_conflicts(client, auth_header, project):
    payload = {"name": "dup", "description": "", "content": ""}
    client.post(BASE, params={"projectId": project["id"]}, json=payload, headers=auth_header)
    r = client.post(BASE, params={"projectId": project["id"]}, json=payload, headers=auth_header)
    assert r.json()["ok"] is False
    assert "已存在" in r.json()["message"]


@pytest.mark.parametrize("bad_name", ["../evil", "a/b", "a\\b", ".", "..", "a:b", "a*b"])
def test_create_skill_invalid_name_rejected(client, auth_header, project, bad_name):
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": bad_name, "description": "", "content": ""},
        headers=auth_header,
    )
    assert r.json()["ok"] is False


def test_create_skill_missing_name_rejected(client, auth_header, project):
    r = client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"description": "", "content": ""},
        headers=auth_header,
    )
    assert r.json()["ok"] is False


# ---------- 查看 ----------

def test_get_skill_returns_content(client, auth_header, project):
    client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "viewer", "description": "看看我", "content": "# 正文内容"},
        headers=auth_header,
    )
    r = client.get(
        f"{BASE}/viewer", params={"projectId": project["id"]}, headers=auth_header
    )
    assert r.json()["ok"] is True
    data = r.json()["data"]
    assert data["name"] == "viewer"
    assert data["description"] == "看看我"
    # content = 正文（已剥离 frontmatter）
    assert "# 正文内容" in data["content"]
    assert "---" not in data["content"]
    # raw = 全文（含 frontmatter）
    assert data["raw"].startswith("---")
    assert "name: viewer" in data["raw"]
    # frontmatter 被解析出来
    assert data["frontmatter"]["name"] == "viewer"
    assert data["frontmatter"]["description"] == "看看我"


def test_get_missing_skill_returns_404(client, auth_header, project):
    r = client.get(
        f"{BASE}/nope", params={"projectId": project["id"]}, headers=auth_header
    )
    assert r.status_code == 404
    assert r.json()["ok"] is False


# ---------- 保存（编辑） ----------

def test_update_skill_writes_back_to_skill_md(client, auth_header, project):
    client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "editable", "description": "旧说明", "content": "旧正文"},
        headers=auth_header,
    )
    md = _skills_dir(project) / "editable" / "SKILL.md"

    r = client.put(
        f"{BASE}/editable",
        params={"projectId": project["id"]},
        json={"description": "新说明", "content": "新正文\n第二行"},
        headers=auth_header,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["message"] == "已保存"

    # 文件真的被改写了
    text = md.read_text(encoding="utf-8")
    assert "description: 新说明" in text
    assert "新正文" in text
    assert "第二行" in text
    assert "旧正文" not in text
    assert "旧说明" not in text

    # 返回的是最新的详情
    data = body["data"]
    assert data["description"] == "新说明"
    assert "新正文" in data["content"]


def test_update_skill_updates_timestamp(client, auth_header, project):
    client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "stamped", "description": "", "content": "x"},
        headers=auth_header,
    )
    before = client.get(
        f"{BASE}/stamped", params={"projectId": project["id"]}, headers=auth_header
    ).json()["data"]["updatedAt"]

    client.put(
        f"{BASE}/stamped",
        params={"projectId": project["id"]},
        json={"description": "d", "content": "y"},
        headers=auth_header,
    )
    after = client.get(
        f"{BASE}/stamped", params={"projectId": project["id"]}, headers=auth_header
    ).json()["data"]["updatedAt"]
    assert after >= before


def test_update_skill_appears_in_list_with_new_description(client, auth_header, project):
    client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "listed", "description": "旧", "content": ""},
        headers=auth_header,
    )
    client.put(
        f"{BASE}/listed",
        params={"projectId": project["id"]},
        json={"description": "新", "content": ""},
        headers=auth_header,
    )
    items = client.get(BASE, params={"projectId": project["id"]}, headers=auth_header).json()["data"]
    assert items[0]["description"] == "新"


def test_update_skill_preserves_other_frontmatter_fields(client, auth_header, project):
    """保存时只覆盖 name / description，frontmatter 里的其它字段要留住"""
    d = _skills_dir(project) / "keepmeta"
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(
        "---\nname: keepmeta\ndescription: 旧\nallowed-tools: Read, Write\n---\n\n正文\n",
        encoding="utf-8",
    )
    r = client.put(
        f"{BASE}/keepmeta",
        params={"projectId": project["id"]},
        json={"description": "新", "content": "新正文"},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    text = (d / "SKILL.md").read_text(encoding="utf-8")
    assert "allowed-tools: Read, Write" in text
    assert "description: 新" in text
    assert "新正文" in text
    # 列表里的说明也变了
    items = client.get(BASE, params={"projectId": project["id"]}, headers=auth_header).json()["data"]
    assert items[0]["description"] == "新"


def test_update_skill_without_frontmatter_adds_it(client, auth_header, project):
    """原本是纯 markdown 的文件，保存后补上 frontmatter（说明要有地方存）"""
    d = _skills_dir(project) / "plain"
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text("# 纯 markdown\n\n没有 frontmatter\n", encoding="utf-8")
    r = client.put(
        f"{BASE}/plain",
        params={"projectId": project["id"]},
        json={"description": "补一个说明", "content": "新正文"},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    text = (d / "SKILL.md").read_text(encoding="utf-8")
    assert text.startswith("---")
    assert "name: plain" in text
    assert "description: 补一个说明" in text
    assert "新正文" in text


def test_update_missing_skill_returns_404(client, auth_header, project):
    r = client.put(
        f"{BASE}/not-exist",
        params={"projectId": project["id"]},
        json={"description": "x", "content": "y"},
        headers=auth_header,
    )
    assert r.status_code == 404
    assert r.json()["ok"] is False


def test_update_skill_invalid_name_rejected(client, auth_header, project):
    r = client.put(
        f"{BASE}/..",
        params={"projectId": project["id"]},
        json={"description": "x", "content": "y"},
        headers=auth_header,
    )
    assert r.json()["ok"] is False


# ---------- 删除 ----------

def test_delete_skill_removes_whole_dir(client, auth_header, project):
    client.post(
        BASE,
        params={"projectId": project["id"]},
        json={"name": "to-delete", "description": "", "content": ""},
        headers=auth_header,
    )
    skill_dir = _skills_dir(project) / "to-delete"
    assert skill_dir.is_dir()

    r = client.delete(
        f"{BASE}/to-delete", params={"projectId": project["id"]}, headers=auth_header
    )
    assert r.json()["ok"] is True
    # 目录真的消失了
    assert not skill_dir.exists()
    # 列表里也没了
    items = client.get(BASE, params={"projectId": project["id"]}, headers=auth_header).json()["data"]
    assert items == []


def test_delete_missing_skill_returns_404(client, auth_header, project):
    r = client.delete(
        f"{BASE}/not-exist", params={"projectId": project["id"]}, headers=auth_header
    )
    assert r.status_code == 404
    assert r.json()["ok"] is False


# ---------- 项目隔离 ----------

def test_skills_are_isolated_per_project(client, auth_header, tmp_path):
    ws_a = tmp_path / "a"
    ws_b = tmp_path / "b"
    ws_a.mkdir()
    ws_b.mkdir()

    def _mk(name, ws):
        r = client.post(
            "/api/projects",
            json={"name": name, "workspace_path": str(ws)},
            headers=auth_header,
        )
        return r.json()["data"]["id"]

    pid_a = _mk("项目A", ws_a)
    pid_b = _mk("项目B", ws_b)

    client.post(
        BASE, params={"projectId": pid_a},
        json={"name": "only-a", "description": "", "content": ""},
        headers=auth_header,
    )

    items_a = client.get(BASE, params={"projectId": pid_a}, headers=auth_header).json()["data"]
    items_b = client.get(BASE, params={"projectId": pid_b}, headers=auth_header).json()["data"]
    assert [i["name"] for i in items_a] == ["only-a"]
    assert items_b == []
    assert (ws_a / ".aiqe" / "skills" / "only-a").is_dir()
    assert not (ws_b / ".aiqe" / "skills" / "only-a").exists()


# ---------- 上传技能包 ----------

def _make_zip(entries: dict[str, str]) -> bytes:
    """entries: {zip 内路径: 内容}"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in entries.items():
            zf.writestr(name, content)
    return buf.getvalue()


def test_upload_skill_package_extracts_to_skills_dir(client, auth_header, project):
    data = _make_zip({
        "my-skill/SKILL.md": "---\nname: my-skill\ndescription: 上传的技能\n---\n\n# 正文\n",
        "my-skill/scripts/run.py": "print('hi')\n",
    })
    r = client.post(
        f"{BASE}/upload",
        params={"projectId": project["id"]},
        files={"file": ("my-skill.zip", data, "application/zip")},
        headers=auth_header,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert len(body["data"]) == 1
    assert body["data"][0]["name"] == "my-skill"
    assert body["data"][0]["description"] == "上传的技能"

    skill_dir = _skills_dir(project) / "my-skill"
    assert skill_dir.is_dir()
    assert (skill_dir / "SKILL.md").is_file()
    assert (skill_dir / "scripts" / "run.py").is_file()

    # 列表里能看到
    items = client.get(BASE, params={"projectId": project["id"]}, headers=auth_header).json()["data"]
    assert [i["name"] for i in items] == ["my-skill"]


def test_upload_skill_package_with_skill_md_at_zip_root(client, auth_header, project):
    data = _make_zip({"SKILL.md": "---\nname: root-skill\ndescription: 根目录技能\n---\n"})
    r = client.post(
        f"{BASE}/upload",
        params={"projectId": project["id"]},
        files={"file": ("root-skill.zip", data, "application/zip")},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    assert (_skills_dir(project) / "root-skill" / "SKILL.md").is_file()


def test_upload_skill_package_with_multiple_skills(client, auth_header, project):
    data = _make_zip({
        "s1/SKILL.md": "---\nname: s1\ndescription: 一\n---\n",
        "s2/SKILL.md": "---\nname: s2\ndescription: 二\n---\n",
    })
    r = client.post(
        f"{BASE}/upload",
        params={"projectId": project["id"]},
        files={"file": ("pack.zip", data, "application/zip")},
        headers=auth_header,
    )
    assert r.json()["ok"] is True
    assert len(r.json()["data"]) == 2
    assert (_skills_dir(project) / "s1" / "SKILL.md").is_file()
    assert (_skills_dir(project) / "s2" / "SKILL.md").is_file()


def test_upload_skill_package_conflicts_with_existing(client, auth_header, project):
    data = _make_zip({"same/SKILL.md": "---\nname: same\n---\n"})
    client.post(
        f"{BASE}/upload",
        params={"projectId": project["id"]},
        files={"file": ("same.zip", data, "application/zip")},
        headers=auth_header,
    )
    r = client.post(
        f"{BASE}/upload",
        params={"projectId": project["id"]},
        files={"file": ("same.zip", data, "application/zip")},
        headers=auth_header,
    )
    assert r.json()["ok"] is False
    assert "已存在" in r.json()["message"]


def test_upload_without_skill_md_rejected(client, auth_header, project):
    data = _make_zip({"readme.txt": "hello"})
    r = client.post(
        f"{BASE}/upload",
        params={"projectId": project["id"]},
        files={"file": ("pack.zip", data, "application/zip")},
        headers=auth_header,
    )
    assert r.json()["ok"] is False
    assert "SKILL.md" in r.json()["message"]


def test_upload_non_zip_rejected(client, auth_header, project):
    r = client.post(
        f"{BASE}/upload",
        params={"projectId": project["id"]},
        files={"file": ("pack.rar", b"not-a-zip", "application/octet-stream")},
        headers=auth_header,
    )
    assert r.json()["ok"] is False
    assert "zip" in r.json()["message"].lower()


def test_upload_zip_slip_rejected(client, auth_header, project, tmp_path):
    """压缩包里的 ../ 路径必须被拦截，不能写到 .aiqe/skills 之外"""
    data = _make_zip({
        "evil/SKILL.md": "---\nname: evil\n---\n",
        "../escaped.txt": "pwned",
    })
    r = client.post(
        f"{BASE}/upload",
        params={"projectId": project["id"]},
        files={"file": ("evil.zip", data, "application/zip")},
        headers=auth_header,
    )
    assert r.json()["ok"] is False
    assert "非法路径" in r.json()["message"]
    # 没有文件逃到 .aiqe 之外
    assert not (project["workspace"] / ".aiqe" / "escaped.txt").exists()
    assert not (project["workspace"].parent / "escaped.txt").exists()


def test_upload_absolute_path_member_rejected(client, auth_header, project):
    data = _make_zip({
        "evil/SKILL.md": "---\nname: evil\n---\n",
        "/tmp/escaped.txt": "pwned",
    })
    r = client.post(
        f"{BASE}/upload",
        params={"projectId": project["id"]},
        files={"file": ("evil.zip", data, "application/zip")},
        headers=auth_header,
    )
    assert r.json()["ok"] is False
    assert "非法路径" in r.json()["message"]


# ---------- service 层（不经过 HTTP） ----------

def test_build_skill_md_contains_frontmatter():
    from app.modules.skill_center.service import build_skill_md

    text = build_skill_md("demo", "这是说明", "# 正文")
    assert text.startswith("---")
    assert "name: demo" in text
    assert "description: 这是说明" in text
    assert "# 正文" in text


def test_description_falls_back_to_first_body_line(tmp_path):
    """没有 frontmatter 时，说明退化为正文第一行有内容的文字"""
    from app.modules.skill_center.service import _split_frontmatter, _first_line_summary

    meta, body = _split_frontmatter("# 标题\n\n这是一段说明文字\n第二段\n")
    assert meta == {}
    assert _first_line_summary(body) == "这是一段说明文字"


def test_sanitize_name():
    from app.modules.skill_center._paths import sanitize_name

    assert sanitize_name("my-skill.zip") == "my-skill"
    assert sanitize_name("路径/我的技能.zip") == "我的技能"
    assert sanitize_name("a:b") == "a_b"
