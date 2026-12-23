import pytest

from app.db.session import SessionLocal
from app.modules.artifact_center import service


def _clean(db):
    db.execute(
        __import__("sqlalchemy").text("DELETE FROM artifact_records"),
    )
    db.commit()


def test_upload_records_and_returns_link(tmp_path, monkeypatch):
    ws = tmp_path / "ws"
    (ws / "report").mkdir(parents=True)
    f = ws / "report" / "r.html"
    f.write_text("<html>ok</html>", encoding="utf-8")

    uploaded = {}

    def fake_upload(local_path, object_name):
        uploaded["local"] = local_path
        uploaded["obj"] = object_name
        return object_name

    monkeypatch.setattr(service.infra, "upload_file", fake_upload)
    monkeypatch.setattr(
        service.infra, "presigned_url",
        lambda name, expires=3600: f"http://minio/{name}"
    )

    db = SessionLocal()
    try:
        _clean(db)
        item = service.upload_artifact(db, "p_test_ar", str(ws), "report/r.html")
        assert item["objectName"] == "p_test_ar/report/r.html"
        assert item["downloadUrl"].endswith("p_test_ar/report/r.html")
        assert item["size"] > 0
        listed = service.list_artifacts(db, "p_test_ar")
        assert listed and listed[0]["object_name"] == "p_test_ar/report/r.html"
        link = service.get_link(db, "p_test_ar", item["id"])
        assert link["downloadUrl"]
    finally:
        _clean(db)
        db.close()


def test_path_outside_workspace_is_rejected(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("s3cret", encoding="utf-8")
    with pytest.raises(Exception):
        service.safe_local_path(str(ws), "../secret.txt")


def test_minio_unavailable_raises_but_local_untouched(tmp_path, monkeypatch):
    ws = tmp_path / "ws"
    ws.mkdir()
    f = ws / "a.txt"
    f.write_text("x", encoding="utf-8")
    monkeypatch.setattr(service.infra, "upload_file", lambda *a, **k: "")
    db = SessionLocal()
    try:
        with pytest.raises(Exception):
            service.upload_artifact(db, "p_test_ar", str(ws), "a.txt")
        assert f.exists()   # 本地文件不受影响
    finally:
        db.close()
