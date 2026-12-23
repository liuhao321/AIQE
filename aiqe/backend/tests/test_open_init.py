from sqlalchemy import text
from app.db import init_db
from app.db.session import SessionLocal
from app.core.security import verify_password


def test_empty_bootstrap_is_idempotent(monkeypatch):
    import secrets
    password = secrets.token_urlsafe(18)
    monkeypatch.setattr(init_db, 'getpass', lambda _:password)
    with SessionLocal() as db:
        assert db.bind.url.database.startswith('aiqe_project_test_')
        db.execute(text('DELETE FROM users'))
        db.commit()
    init_db.main()
    init_db.main()
    with SessionLocal() as db:
        users = db.execute(text('SELECT username,password_hash FROM users')).all()
        assert len(users) == 1 and users[0].username == 'admin'
        assert verify_password(password, users[0].password_hash)


def test_no_queue_thread_without_redis(monkeypatch):
    from app.modules.collect_task import queue
    monkeypatch.setattr(queue.settings, "REDIS_URL", "")
    monkeypatch.setattr(queue, "_consumer", None)
    queue.start_consumer()
    assert queue._consumer is None
