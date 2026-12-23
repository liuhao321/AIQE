"""chat 模块测试：工具权限 + 悬空工具调用的收尾

背景：AgentScope 默认权限模式会把 Write/Edit/Bash 判成 ASK，工具调用停在
`ToolCallState.ASKING` 等人工确认 —— Web 聊天没有人能确认，回复就停在半截，
还会把这份「停住」的状态存进库，下一轮整个会话直接报废：

    ValueError: Agent is waiting for 1 tool calls and external execution
    results for 0 tool calls, but received no event.

这里覆盖两件事：
1. 权限改成「无人值守」之后，工作区内的写能正常执行，其余一律 DENY（不挂起）
2. 库里遗留的脏状态，下一轮能自愈；错误信息说人话
"""
import json
import sys
from pathlib import Path

import pytest
from agentscope.formatter import AnthropicChatFormatter
from agentscope.message import (
    Msg,
    TextBlock,
    ToolCallBlock,
    ToolCallState,
    ToolResultBlock,
    ToolResultState,
    UserMsg,
)
from agentscope.model import ChatResponse
from agentscope.permission import PermissionEngine, PermissionMode
from agentscope.state import AgentState
from sqlalchemy import text

from app.config import settings
from app.db.session import SessionLocal
from app.modules.chat import service, session_store
from app.modules.chat.workspace import ProjectBackend, WorkspaceAccessError

from .test_chat import FakeChatModel


@pytest.fixture
def fake_model(monkeypatch):
    """把 service 里用到的 build_model 换成假的模型（不联网、不消耗额度）"""
    model = FakeChatModel()
    monkeypatch.setattr(service, "build_model", lambda stream=False, config=None: model)
    return model


class ToolCallingChatModel(FakeChatModel):
    """按脚本返回工具调用 / 文本

    `scripts` 里每一项：str = 模型的文本回复；list[ToolCallBlock] = 工具调用。
    """

    def __init__(self, scripts=None, **kwargs):
        super().__init__(**kwargs)
        self.scripts = list(scripts or ["好的"])
        self.index = 0

    async def _call_api(self, model_name, messages, tools=None, tool_choice=None, **kwargs):
        self.calls.append(messages)
        item = self.scripts[min(self.index, len(self.scripts) - 1)]
        self.index += 1
        content = [TextBlock(text=item)] if isinstance(item, str) else list(item)
        if self.stream:
            async def _gen():
                yield ChatResponse(content=content, is_last=True)

            return _gen()
        return ChatResponse(content=content, is_last=True)


def _write_call(file_path: str, content: str = "hello", call_id: str = "tc1"):
    """构造一个 Write 工具调用"""
    return ToolCallBlock(
        id=call_id,
        name="Write",
        input=json.dumps({"file_path": file_path, "content": content}),
    )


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


def _poisoned_state() -> AgentState:
    """构造一份「停在等待人工确认」的状态（改权限之前写下的那种）"""
    state = AgentState(session_id="poisoned")
    state.context.append(
        Msg(
            id=state.reply_id,
            role="user",
            name="user",
            content=[TextBlock(text="帮我写个文件")],
        ),
    )
    state.context.append(
        Msg(
            id=state.reply_id,
            role="assistant",
            name=settings.AI_AGENT_NAME,
            content=[
                ToolCallBlock(
                    id="tc1",
                    name="Write",
                    input=json.dumps({"file_path": "x.txt", "content": "y"}),
                    state=ToolCallState.ASKING,
                ),
            ],
        ),
    )
    return state


# ============================================================
# 权限配置
# ============================================================


@pytest.mark.asyncio
async def test_prepare_run_sets_dont_ask_mode(fake_model, tmp_path):
    """权限用 DONT_ASK（引擎保证永不返回 ASK），并把工作目录挂上"""
    workspace = _make_project(tmp_path)
    db = SessionLocal()
    try:
        run = await service.prepare_run(
            db, session_id="perm-0", user_id="u001", project_id="pjtest", stream=False,
        )
    finally:
        db.close()

    ctx = run.state.permission_context
    assert ctx.mode == PermissionMode.DONT_ASK
    assert workspace in ctx.working_directories
    assert ctx.working_directories[workspace].path == workspace


@pytest.mark.asyncio
async def test_write_inside_workspace_is_allowed(fake_model, tmp_path):
    """工作区内的写 → ALLOW（不再询问）"""
    workspace = _make_project(tmp_path)
    db = SessionLocal()
    try:
        run = await service.prepare_run(
            db, session_id="perm-1", user_id="u001", project_id="pjtest", stream=False,
        )
    finally:
        db.close()

    write = await run.agent.toolkit.get_tool("Write")
    engine = PermissionEngine(run.state.permission_context)
    decision = await engine.check_permission(
        write, {"file_path": str(Path(workspace) / "a.txt"), "content": "x"},
    )
    assert decision.behavior.value == "allow"


@pytest.mark.asyncio
async def test_write_outside_workspace_is_denied(fake_model, tmp_path):
    """工作区外的写 → DENY（不是 ASK，绝不能挂起）"""
    workspace = _make_project(tmp_path)
    outside = tmp_path / "outside.txt"
    db = SessionLocal()
    try:
        run = await service.prepare_run(
            db, session_id="perm-2", user_id="u001", project_id="pjtest", stream=False,
        )
    finally:
        db.close()

    write = await run.agent.toolkit.get_tool("Write")
    engine = PermissionEngine(run.state.permission_context)
    decision = await engine.check_permission(
        write, {"file_path": str(outside), "content": "x"},
    )
    assert decision.behavior.value == "deny"


@pytest.mark.asyncio
async def test_write_dangerous_file_is_denied(fake_model, tmp_path):
    """工作区内的 .env → DENY（安全检查不可绕过），也不是 ASK"""
    workspace = _make_project(tmp_path)
    db = SessionLocal()
    try:
        run = await service.prepare_run(
            db, session_id="perm-3", user_id="u001", project_id="pjtest", stream=False,
        )
    finally:
        db.close()

    write = await run.agent.toolkit.get_tool("Write")
    engine = PermissionEngine(run.state.permission_context)
    decision = await engine.check_permission(
        write, {"file_path": str(Path(workspace) / ".env"), "content": "X=1"},
    )
    assert decision.behavior.value == "deny"


# ============================================================
# 回归：工作区内的写不会被挂起
# ============================================================


@pytest.mark.asyncio
async def test_write_tool_call_is_not_parked(tmp_path, monkeypatch):
    """智能体调用 Write → 文件真的落盘，工具调用收尾，没有 ASKING"""
    workspace = _make_project(tmp_path)
    target = Path(workspace) / "hello.txt"
    model = ToolCallingChatModel(
        scripts=[[_write_call(str(target), "hi")], "写好了"],
    )
    monkeypatch.setattr(service, "build_model", lambda stream=False, config=None: model)

    db = SessionLocal()
    try:
        run = await service.prepare_run(
            db, session_id="perm-4", user_id="u001", project_id="pjtest", stream=False,
        )
        await run.agent.reply(UserMsg(name="user", content="写个文件"))
    finally:
        db.close()

    assert target.read_text(encoding="utf-8") == "hi"
    assert not run.state.has_awaiting_tool_calls(settings.AI_AGENT_NAME)
    for msg in run.state.context:
        for block in msg.get_content_blocks("tool_call"):
            assert block.state != ToolCallState.ASKING


@pytest.mark.asyncio
async def test_denied_write_is_fed_back_to_model(tmp_path, monkeypatch):
    """被拒的调用把「拒绝原因」回喂给模型，会话能继续（不挂起）"""
    workspace = _make_project(tmp_path)
    model = ToolCallingChatModel(
        scripts=[
            [_write_call(str(Path(workspace) / ".env"), "X=1")],
            "好的，我不写 .env 了",
        ],
    )
    monkeypatch.setattr(service, "build_model", lambda stream=False, config=None: model)

    db = SessionLocal()
    try:
        run = await service.prepare_run(
            db, session_id="perm-5", user_id="u001", project_id="pjtest", stream=False,
        )
        await run.agent.reply(UserMsg(name="user", content="写个 .env"))
    finally:
        db.close()

    assert not (Path(workspace) / ".env").exists()
    assert not run.state.has_awaiting_tool_calls(settings.AI_AGENT_NAME)
    # 第二轮模型收到的消息里有被拒的工具结果
    second = model.calls[1]
    results = [
        block
        for msg in second
        for block in msg.content
        if isinstance(block, ToolResultBlock)
    ]
    assert results, "被拒的工具调用应该有一条结果回喂给模型"
    assert results[0].state == ToolResultState.DENIED


# ============================================================
# 悬空工具调用的收尾
# ============================================================


def test_close_parked_tool_calls_appends_tool_result():
    """收尾：状态置 FINISHED + 追加一条工具结果"""
    state = _poisoned_state()
    closed = session_store.close_parked_tool_calls(state)

    assert closed == 1
    tail = state.context[-1]
    call = tail.get_content_blocks("tool_call")[0]
    assert call.state == ToolCallState.FINISHED
    results = tail.get_content_blocks("tool_result")
    assert len(results) == 1
    assert results[0].id == call.id
    assert not state.has_awaiting_tool_calls(settings.AI_AGENT_NAME)


@pytest.mark.asyncio
async def test_healed_context_formats_to_valid_messages():
    """收尾后的上下文能正常格式化（assistant 带 tool_calls 后面有 tool 结果）

    不收尾的话，这条 assistant 消息带着「有 tool_calls 却没有 tool 结果」发给模型，
    网关会直接报 tool_calls must be followed by tool messages（HTTP 400）。
    """
    state = _poisoned_state()
    session_store.close_parked_tool_calls(state)

    formatter = AnthropicChatFormatter()
    formatted = await formatter.format(state.context)
    roles = [m.get("role") for m in formatted]
    assert "user" in roles
    # 有工具结果 —— Anthropic / OpenAI 都要求 tool_result 跟在 tool_use 之后
    result_ids = [
        block.get("tool_use_id")
        for m in formatted
        for block in (m.get("content") or [])
        if isinstance(block, dict) and block.get("type") == "tool_result"
    ]
    assert result_ids == ["tc1"], f"格式化结果里没有对应的工具结果：{formatted}"
    # assistant 的 tool_use 之后必须紧跟一条带结果的 user 消息
    tool_use_index = next(
        i for i, m in enumerate(formatted)
        if any(
            isinstance(b, dict) and b.get("type") == "tool_use"
            for b in (m.get("content") or [])
        )
    )
    assert tool_use_index + 1 < len(formatted), "tool_use 之后没有跟结果消息"


def test_save_state_never_persists_asking_tool_call():
    """落库的状态里不再有 asking（改之前的 bug 就是这么来的）"""
    state = _poisoned_state()
    db = SessionLocal()
    try:
        session_store.save_state(db, "sess-ask", "u001", state, project_id="pjtest")
        row = db.execute(
            text("SELECT state_json FROM chat_sessions WHERE id = 'sess-ask'"),
        ).first()
    finally:
        db.close()

    assert row is not None
    assert '"asking"' not in row[0]


def test_permission_mode_survives_db_round_trip():
    """权限模式跟着状态落库（下一轮 load 出来还是无人值守）"""
    state = AgentState(session_id="perm-round")
    state.permission_context.mode = PermissionMode.DONT_ASK
    db = SessionLocal()
    try:
        session_store.save_state(db, "sess-perm", "u001", state)
        loaded = session_store.load_state(db, "sess-perm", "u001")
    finally:
        db.close()

    assert loaded is not None
    assert loaded.permission_context.mode == PermissionMode.DONT_ASK


def test_load_state_heals_persisted_asking_tool_call():
    """读出来的时候就把遗留的悬空调用收掉"""
    state = _poisoned_state()
    db = SessionLocal()
    try:
        # 直接塞一条脏数据（绕开 save_state 的收尾）
        db.execute(
            text("INSERT INTO chat_sessions "
                 "(id, user_id, project_id, title, state_json, message_count, created_at, updated_at) "
                 "VALUES ('sess-dirty', 'u001', '', '', :st, 2, 0, 0)"),
            {"st": state.model_dump_json()},
        )
        db.commit()

        loaded = session_store.load_state(db, "sess-dirty", "u001")
    finally:
        db.close()

    assert loaded is not None
    assert not loaded.has_awaiting_tool_calls(settings.AI_AGENT_NAME)
    assert loaded.context[-1].get_content_blocks("tool_result")


def test_chat_with_dirty_session_still_works(client, auth_header, fake_model):
    """库里留着脏状态的会话，再发消息不会报 ValueError"""
    state = _poisoned_state()
    db = SessionLocal()
    try:
        db.execute(
            text("INSERT INTO chat_sessions "
                 "(id, user_id, project_id, title, state_json, message_count, created_at, updated_at) "
                 "VALUES ('sess-dirty2', 'u001', '', '', :st, 2, 0, 0)"),
            {"st": state.model_dump_json()},
        )
        db.commit()
    finally:
        db.close()

    r = client.post(
        "/api/chat",
        json={"message": "继续", "session_id": "sess-dirty2"},
        headers=auth_header,
    )
    body = r.json()
    assert body["ok"] is True
    assert "Agent is waiting" not in (body.get("message") or "")


def test_model_error_message_translates_awaiting_tool_calls():
    """报错说人话，而不是把 AgentScope 的英文异常直接甩给用户"""
    msg = service._model_error_message(
        ValueError(
            "Agent is waiting for 1 tool calls and external execution results "
            "for 0 tool calls, but received no event.",
        ),
    )
    assert "等待人工确认" in msg
    assert "模型调用失败：Agent is waiting" not in msg


# ============================================================
# 语言要求
# ============================================================


def _system_texts(model) -> list[str]:
    """从假模型的入参里抽出系统提示词"""
    texts: list[str] = []
    for msg in model.calls[0]:
        if getattr(msg, "role", "") != "system":
            continue
        for block in msg.content:
            if hasattr(block, "text"):
                texts.append(block.text)
    return texts


def test_reply_language_is_forced_by_platform(client, auth_header, fake_model):
    """平台自己追加语言要求 → 智能体必须用中文回复

    选了智能体之后，智能体自己的提示词会**整个替换**平台默认提示词，
    所以「用中文回答」不能只写在 AI_AGENT_SYSTEM_PROMPT 里。
    """
    client.post("/api/chat", json={"message": "你好"}, headers=auth_header)
    system_texts = _system_texts(fake_model)
    assert system_texts, "模型入参里应该有系统提示词"
    assert any("简体中文" in t for t in system_texts), (
        f"系统提示词里没有语言要求：{system_texts}"
    )


def test_reply_language_can_be_disabled(monkeypatch):
    """AI_REPLY_LANGUAGE 留空 → 不追加语言要求"""
    monkeypatch.setattr(settings, "AI_REPLY_LANGUAGE", "")
    prompt = service._language_requirement()
    assert prompt == ""


def test_language_requirement_mentions_chinese():
    """语言要求本身的内容"""
    prompt = service._language_requirement()
    assert "简体中文" in prompt
    assert "始终使用" in prompt


# ============================================================
# Bash：默认打开 + 放行规则 + 路径守卫
# ============================================================


@pytest.mark.asyncio
async def test_bash_allow_rule_added_when_enabled(fake_model, tmp_path, monkeypatch):
    """开了 Bash → 权限上下文里要有 Bash 的放行规则

    光把工具挂上没用：DONT_ASK 下 `aiqe-web-record record <url>` 既不是只读
    也不是文件操作，会落到模式兜底 = DENY。
    """
    from agentscope.permission import PermissionBehavior

    monkeypatch.setattr(settings, "AI_ENABLE_BASH_TOOL", True)
    _make_project(tmp_path)
    db = SessionLocal()
    try:
        run = await service.prepare_run(
            db, session_id="bash-1", user_id="u001", project_id="pjtest", stream=False,
        )
    finally:
        db.close()

    rules = run.state.permission_context.allow_rules.get("Bash") or []
    assert rules, "Bash 应该有一条放行规则"
    assert rules[0].behavior == PermissionBehavior.ALLOW
    assert rules[0].rule_content is None  # 工具级放行


@pytest.mark.asyncio
async def test_bash_allow_rule_removed_when_disabled(fake_model, tmp_path, monkeypatch):
    """关了 Bash → 放行规则也要撤掉（别留着后门）"""
    monkeypatch.setattr(settings, "AI_ENABLE_BASH_TOOL", False)
    _make_project(tmp_path)
    db = SessionLocal()
    try:
        run = await service.prepare_run(
            db, session_id="bash-2", user_id="u001", project_id="pjtest", stream=False,
        )
    finally:
        db.close()

    assert "Bash" not in run.state.permission_context.allow_rules


@pytest.mark.asyncio
async def test_bash_permission_allows_record_command(fake_model, tmp_path, monkeypatch):
    """录制命令放行，但危险命令和注入结构仍然拒绝"""
    from agentscope.permission import PermissionEngine

    monkeypatch.setattr(settings, "AI_ENABLE_BASH_TOOL", True)
    workspace = _make_project(tmp_path)
    db = SessionLocal()
    try:
        run = await service.prepare_run(
            db, session_id="bash-3", user_id="u001", project_id="pjtest", stream=False,
        )
    finally:
        db.close()

    bash = await run.agent.toolkit.get_tool("Bash")
    engine = PermissionEngine(run.state.permission_context)

    async def _decide(command: str):
        decision = await engine.check_permission(bash, {"command": command})
        return decision.behavior.value

    assert await _decide("aiqe-web-record record http://demo.example.com") == "allow"
    assert await _decide("ls -la") == "allow"
    # 安全检查在 allow 规则之前跑 → 这些仍然拒绝
    assert await _decide("rm -rf /") == "deny"
    assert await _decide("echo $(whoami)") == "deny"


def test_guard_allows_url_in_command(tmp_path):
    """命令里的 URL 不是文件路径 → 不能被当成绝对路径拒掉"""
    root = tmp_path / "ws"
    root.mkdir()
    backend = ProjectBackend(str(root))
    backend._guard_command(["aiqe-web-record", "record", "http://demo.example.com"])
    backend._guard_command(
        ["start", "", "/min", "aiqe-web-record", "record", "https://a.b.com/x?y=1"],
    )


def test_guard_still_blocks_escapes(tmp_path):
    """越界路径照旧拒绝（URL 放行不能把守卫放松了）"""
    root = tmp_path / "ws"
    root.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("s3cret", encoding="utf-8")
    backend = ProjectBackend(str(root))
    for bad in (
        ["cat", str(outside)],
        ["cat", "../secret.txt"],
        ["cat", "/etc/passwd"],
        ["cat", "C:/Windows/win.ini"],
        ["curl", "file:///etc/passwd"],
    ):
        with pytest.raises(WorkspaceAccessError):
            backend._guard_command(bad)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows 专属：cmd 的引号/代码页行为")
@pytest.mark.asyncio
async def test_bash_keeps_quotes_and_chinese(tmp_path):
    """Windows 上：命令里的引号、中文路径、中文输出都要正确

    AgentScope 的 Bash 用 `cmd /c <整条命令>`，Python 的 `list2cmdline` 会把
    `"` 转义成 `\\"`，而 cmd 只认 `^` —— 不修的话：
    - `echo "x"` 实际输出 `\\"x\\"`
    - `start "" /min x` 的空标题被拆成 `\\` → 弹「找不到 '\\\\' 文件」的窗并卡住
    """
    root = tmp_path / "ws"
    root.mkdir()
    (root / "数据.txt").write_text("文件内容OK", encoding="utf-8")
    backend = ProjectBackend(str(root))

    result = await backend.exec_shell(["cmd", "/c", 'echo "hello world"'])
    assert '"hello world"' in result.stdout.decode("utf-8", "replace")

    result = await backend.exec_shell(["cmd", "/c", "type 数据.txt"])
    assert "文件内容OK" in result.stdout.decode("utf-8", "replace")

    # cmd 的**内建**命令（echo/type）按 OEM 码页输出（中文 Windows = GBK），
    # 按 utf-8 解必然乱码；平台写临时 .cmd 时故意不切 chcp（切了会把命令行拦腰截断）。
    # 所以中文透传用外部命令验证 —— 平台给子进程设了 PYTHONIOENCODING=utf-8，
    # 输出就是 UTF-8，AI 读到的也是正常中文。
    result = await backend.exec_shell(
        ["cmd", "/c", "python -c \"print('输出中文')\""]
    )
    assert "输出中文" in result.stdout.decode("utf-8", "replace")
