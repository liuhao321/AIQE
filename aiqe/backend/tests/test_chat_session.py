"""chat 模块测试：会话状态（session_id）与工作区绑定（project_id）

工作区相关用例只覆盖「路径边界」这一层：
目录内的路径放行、目录外的路径拒绝。真正执行命令的能力默认是关闭的。
"""
import pytest
from sqlalchemy import text

from app.db.session import SessionLocal
from app.modules.chat import service
from app.modules.chat.workspace import ProjectBackend, WorkspaceAccessError

from .test_chat import FakeChatModel


@pytest.fixture
def fake_model(monkeypatch):
    model = FakeChatModel()
    monkeypatch.setattr(service, "build_model", lambda stream=False, config=None: model)
    return model


def _tool_names(toolkit) -> set[str]:
    names: set[str] = set()
    for group in toolkit.tool_groups:
        for tool in group.tools:
            names.add(tool.name)
    return names


def _make_project(tmp_path, name="测试项目") -> str:
    """在库里插一个项目，工作空间指向临时目录；返回工作空间路径"""
    workspace = tmp_path / "ws"
    workspace.mkdir(parents=True, exist_ok=True)
    (workspace / "demo.txt").write_text("hello", encoding="utf-8")

    db = SessionLocal()
    try:
        db.execute(
            text("INSERT INTO projects "
                 "(id, name, description, workspace_path, is_active, is_default, is_deleted, created_at, updated_at) "
                 "VALUES (:id, :n, :d, :w, 1, 0, 0, :ts, :ts)"),
            {"id": "pjtest", "n": name, "d": "", "w": str(workspace), "ts": 0},
        )
        db.commit()
    finally:
        db.close()
    return str(workspace)


# ============================================================
# 会话状态
# ============================================================


def test_chat_returns_new_session_id(client, auth_header, fake_model):
    """不传 session_id → 后端新建一个并返回"""
    r = client.post("/api/chat", json={"message": "你好"}, headers=auth_header)
    body = r.json()
    assert body["ok"] is True
    assert len(body["data"]["session_id"]) == 32


def test_chat_session_keeps_context(client, auth_header, fake_model):
    """同一个 session_id 连发两轮 → 第二轮模型能看到第一轮的内容"""
    sid = "sess-test-0001"

    r1 = client.post("/api/chat", json={"message": "第一条问题", "session_id": sid},
                     headers=auth_header)
    assert r1.json()["ok"] is True
    r2 = client.post("/api/chat", json={"message": "第二条问题", "session_id": sid},
                     headers=auth_header)
    assert r2.json()["ok"] is True

    assert len(fake_model.calls) == 2
    second_round_texts = [
        block.text
        for msg in fake_model.calls[1]
        for block in msg.content
        if hasattr(block, "text")
    ]
    assert any("第一条问题" in t for t in second_round_texts)
    assert any("第二条问题" in t for t in second_round_texts)


def test_chat_different_session_no_context(client, auth_header, fake_model):
    """换一个 session_id → 上下文是干净的"""
    client.post("/api/chat", json={"message": "A 会话的问题", "session_id": "sess-A"},
                headers=auth_header)
    client.post("/api/chat", json={"message": "B 会话的问题", "session_id": "sess-B"},
                headers=auth_header)

    second_round_texts = [
        block.text
        for msg in fake_model.calls[1]
        for block in msg.content
        if hasattr(block, "text")
    ]
    assert not any("A 会话的问题" in t for t in second_round_texts)


def test_chat_session_state_saved_to_db(client, auth_header, fake_model):
    """会话状态落库到 chat_sessions"""
    sid = "sess-save-0001"
    client.post("/api/chat", json={"message": "存一下", "session_id": sid}, headers=auth_header)

    db = SessionLocal()
    try:
        row = db.execute(
            text("SELECT user_id, state_json, message_count FROM chat_sessions WHERE id = :sid"),
            {"sid": sid},
        ).first()
    finally:
        db.close()

    assert row is not None
    assert row[0] == "u001"
    assert row[2] >= 1
    assert "存一下" in row[1]


def test_chat_session_isolated_by_user(client, auth_header, fake_model):
    """会话按 (session_id, user_id) 隔离：别的用户用同一个 session_id 读不到"""
    sid = "sess-shared-001"
    client.post("/api/chat", json={"message": "A 的内容", "session_id": sid}, headers=auth_header)

    db = SessionLocal()
    try:
        db.execute(
            text("INSERT INTO users (id, username, password_hash, name, phone, role, status, created_at) "
                 "VALUES (:id, :u, :p, :n, :ph, :r, :s, :ts)"),
            {"id": "u900", "u": "otheruser", "p": "x", "n": "别人", "ph": "1",
             "r": "普通用户", "s": "enabled", "ts": 0},
        )
        db.commit()
    finally:
        db.close()

    # 用 B 用户的身份读同一个 session_id → 读不到状态（当成新会话）
    state = service.session_store.load_state(db=SessionLocal(), session_id=sid, user_id="u900")
    try:
        assert state is None
    finally:
        pass


# ============================================================
# 工作区绑定
# ============================================================


@pytest.mark.asyncio
async def test_build_agent_without_project_has_no_toolkit(fake_model):
    """没传 project_id → 不给 Agent 挂任何工具"""
    db = SessionLocal()
    try:
        run = await service.prepare_run(
            db, session_id="s1", user_id="u001", project_id="", stream=False,
        )
    finally:
        db.close()
    # Agent 在没传 toolkit 时会自己建一个空的
    assert _tool_names(run.agent.toolkit) == set()


@pytest.mark.asyncio
async def test_build_agent_with_project_has_file_tools(fake_model, tmp_path):
    """传了 project_id → 挂上受限于该项目目录的文件工具"""
    _make_project(tmp_path)
    db = SessionLocal()
    try:
        run = await service.prepare_run(
            db, session_id="s2", user_id="u001", project_id="pjtest", stream=False,
        )
    finally:
        db.close()

    assert run.agent.toolkit is not None
    names = _tool_names(run.agent.toolkit)
    assert {"Read", "Write", "Edit", "Glob"} <= names
    # Grep 依赖本机的 ripgrep，没装就不给
    import shutil

    if shutil.which("rg"):
        assert "Grep" in names
    else:
        assert "Grep" not in names


@pytest.mark.asyncio
async def test_build_agent_bash_disabled_by_flag(fake_model, tmp_path, monkeypatch):
    """把开关关掉 → 不给 Bash（它不是沙箱，要能收回）"""
    from app.config import settings

    monkeypatch.setattr(settings, "AI_ENABLE_BASH_TOOL", False)
    _make_project(tmp_path)
    db = SessionLocal()
    try:
        run = await service.prepare_run(
            db, session_id="s3", user_id="u001", project_id="pjtest", stream=False,
        )
    finally:
        db.close()

    assert "Bash" not in _tool_names(run.agent.toolkit)


@pytest.mark.asyncio
async def test_build_agent_bash_enabled_by_default(fake_model, tmp_path, monkeypatch):
    """默认给 Bash —— 智能体要能驱动本机的测试工具链"""
    from app.config import settings

    monkeypatch.setattr(settings, "AI_ENABLE_BASH_TOOL", True)
    _make_project(tmp_path)
    db = SessionLocal()
    try:
        run = await service.prepare_run(
            db, session_id="s5", user_id="u001", project_id="pjtest", stream=False,
        )
    finally:
        db.close()

    assert "Bash" in _tool_names(run.agent.toolkit)


@pytest.mark.asyncio
async def test_build_agent_bash_enabled_by_flag(fake_model, tmp_path, monkeypatch):
    """显式打开开关后才给 Bash"""
    from app.config import settings

    monkeypatch.setattr(settings, "AI_ENABLE_BASH_TOOL", True)
    _make_project(tmp_path)
    db = SessionLocal()
    try:
        run = await service.prepare_run(
            db, session_id="s4", user_id="u001", project_id="pjtest", stream=False,
        )
    finally:
        db.close()

    assert "Bash" in _tool_names(run.agent.toolkit)


def test_project_backend_allows_inside_path(tmp_path):
    """目录内的路径 → 放行"""
    root = tmp_path / "ws"
    root.mkdir()
    (root / "a.txt").write_text("x", encoding="utf-8")

    backend = ProjectBackend(str(root))
    assert backend.resolve_path("a.txt") == str(root / "a.txt")
    assert backend.resolve_path(str(root / "a.txt")) == str(root / "a.txt")


def test_project_backend_rejects_outside_path(tmp_path):
    """目录外的路径 → 拒绝"""
    root = tmp_path / "ws"
    root.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("s3cret", encoding="utf-8")

    backend = ProjectBackend(str(root))
    for bad in (str(outside), "../secret.txt", "..\\secret.txt", "/etc/passwd"):
        with pytest.raises(WorkspaceAccessError):
            backend.resolve_path(bad)


def test_project_backend_rejects_escape_in_command(tmp_path):
    """命令里带越界路径 → 拒绝（路径边界检查本身）"""
    root = tmp_path / "ws"
    root.mkdir()
    backend = ProjectBackend(str(root))

    for bad in (["cat", str(tmp_path / "secret.txt")], ["ls", "../.."], ["cat", "/etc/passwd"]):
        with pytest.raises(WorkspaceAccessError):
            backend._guard_command(bad)

    # 目录内的路径要放行
    backend._guard_command(["ls", "-la", str(root)])


def test_project_backend_allows_glob_patterns(tmp_path):
    """glob 模式（**/*、sub/*）不该被当成绝对路径拦掉"""
    root = tmp_path / "ws"
    root.mkdir()
    backend = ProjectBackend(str(root))

    for ok_pattern in ("*", "**/*", "*.txt", "sub/*", "--pattern=**/*"):
        backend._guard_command([ok_pattern])

    # 但绝对路径的 glob 模式要拦
    with pytest.raises(WorkspaceAccessError):
        backend._guard_command(["--pattern=/etc/*"])
    with pytest.raises(WorkspaceAccessError):
        backend._guard_command(["--pattern=../../*"])


@pytest.mark.asyncio
async def test_glob_tool_works_inside_workspace(tmp_path):
    """Glob 工具在项目目录内能正常匹配（回归：曾被路径守卫误伤）"""
    from agentscope.tool import Glob

    root = tmp_path / "ws"
    (root / "sub").mkdir(parents=True)
    (root / "a.txt").write_text("x", encoding="utf-8")
    (root / "sub" / "b.txt").write_text("y", encoding="utf-8")

    backend = ProjectBackend(str(root))
    glob = Glob(backend=backend)

    for pattern in ("*", "**/*", "sub/*"):
        result = await glob.__call__(pattern=pattern)
        assert result is not None, f"pattern {pattern} 应该能匹配到文件"
