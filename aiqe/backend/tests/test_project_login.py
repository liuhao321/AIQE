"""登录首页选择默认项目，只在列表为空时需要补建。"""
from pathlib import Path

from sqlalchemy import text

from app.config import settings
from app.db.session import SessionLocal


def test_empty_workspace_bootstrap(client, auth_header):
    path = "/api/projects/ensure-default"
    assert client.get("/api/projects", headers=auth_header).json()["data"] == []
    assert client.post(path).status_code == 401
    response = client.post(path, headers=auth_header).json()
    assert response["ok"], response
    project = response["data"]
    assert project["isActive"] and project["isDefault"]
    root = Path(project["workspacePath"])
    assert root.parent == settings.workspace_root_path and root.is_dir()
    assert (root / "AI-需求管理").is_dir()
    assert client.post(path, headers=auth_header).json()["data"]["id"] == project["id"]
    assert client.get("/api/projects", headers=auth_header).json()["data"] == [project]


def test_does_not_adopt_disabled_workspace(client, auth_header, tmp_path):
    old = tmp_path / "old"
    old.mkdir()
    (old / "data").write_text("untouched")
    with SessionLocal() as db:
        db.execute(text("""INSERT INTO projects (id, name, workspace_path, is_default, is_active, created_at, updated_at)
                           VALUES ('disabled', '默认项目', :ws, 1, 0, 1, 1)"""), {"ws":str(old)})
        db.commit()
    p = client.post("/api/projects/ensure-default", headers=auth_header).json()["data"]
    assert p["id"] != "disabled" and p["isDefault"] and p["name"] != "默认项目"
    assert (old / "data").read_text() == "untouched"


def test_existing_project_precedence(client, auth_header, tmp_path):
    url = "/api/projects"
    first = client.post(url, headers=auth_header, json={"name":"First"}).json()["data"]
    assert client.post(url+"/ensure-default",headers=auth_header).json()["data"] == first
    with SessionLocal() as db:
        db.execute(text("UPDATE projects SET is_default=1, created_at=1 WHERE id=:id"), {"id":first["id"]})
        db.commit()
    client.post(url,headers=auth_header,json={"name":"Other"})
    projects = client.get(url,headers=auth_header).json()["data"]
    assert len(projects)==2 and projects[0]["id"]==first["id"]
    assert client.post(url+"/ensure-default",headers=auth_header).json()["data"] == projects[0]

