from pathlib import Path

from aiqe_web_record.paths import make_batch_dir


def test_creates_batch_dir(tmp_path: Path):
    """make_batch_dir 返回 `<root>/AI-信息采集`（不再套时间戳批次层）；
    module/func/img/json 子目录在采集时才创建。"""
    bid = "20260102-030405"
    out = make_batch_dir(tmp_path, bid)
    assert out == tmp_path / "AI-信息采集"
    assert out.is_dir()
    # No web/ intermediate layer.
    assert not (tmp_path / "web").exists()


def test_idempotent_when_called_twice(tmp_path: Path):
    bid = "20260102-030405"
    a = make_batch_dir(tmp_path, bid)
    b = make_batch_dir(tmp_path, bid)
    assert a == b
    assert a.is_dir()
