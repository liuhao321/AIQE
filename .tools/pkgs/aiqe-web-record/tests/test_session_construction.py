from pathlib import Path

from aiqe_web_record.paths import generate_batch_id
from aiqe_web_record.session import RecorderSession


def test_init_assigns_paths_and_seq(monkeypatch, tmp_path: Path):
    # Freeze batch id for determinism
    fixed = "20260102-030405"
    monkeypatch.setattr(
        "aiqe_web_record.session.generate_batch_id", lambda *a, **k: fixed
    )

    s = RecorderSession(url="https://example.com", output_root=str(tmp_path))

    assert s.url == "https://example.com"
    assert s._batch_id == fixed
    # 目录按语义组织：不再套时间戳批次层
    assert s._batch_dir == tmp_path / "AI-信息采集"
    assert s._batch_dir.is_dir()
    # img/json 子目录在第一次采集时才创建
    assert not (s._batch_dir / "img").exists()
    assert s._captures == 0
