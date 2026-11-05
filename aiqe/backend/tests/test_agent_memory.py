"""agent_memory 模块测试：跨会话长期记忆

覆盖：
- 记忆目录的推导（<智能体工作目录>/Memory）
- ensure_layout 幂等建目录 + 建 MEMORY.md（已有内容不覆盖）
- AgenticMemoryMiddleware 的装配（workdir 稳定、默认 LocalBackend）
- 记忆目录进可写工作目录白名单（Write 才不会被拒）
- 「长期记忆使用约定」提示词内容
- ProjectBackend 的 extra_roots（文件工具显式放行记忆目录）

这些用例都不碰数据库。
"""
from pathlib import Path

import pytest
from agentscope.state import AgentState

from app.modules.agent_memory import service as agent_memory
from app.modules.chat.workspace import ProjectBackend, WorkspaceAccessError


@pytest.fixture
def agent_dir(tmp_path) -> Path:
    """一个「智能体工作目录」（建智能体时定死的那个稳定路径）"""
    d = tmp_path / "ws" / ".aiqe" / "agents" / "agent_20261030120000"
    d.mkdir(parents=True)
    return d


def test_memory_dir_derives_from_agent_dir(agent_dir):
    """记忆目录 = <智能体工作目录>/Memory"""
    assert agent_memory.memory_dir_of(str(agent_dir)) == str(
        agent_dir / "Memory",
    )


def test_memory_dir_empty_when_no_agent_dir():
    """智能体没有工作目录 → 没有记忆目录（默认对话不受影响）"""
    assert agent_memory.memory_dir_of("") == ""
    assert agent_memory.ensure_layout("") == ""
    assert agent_memory.build_middleware("") is None
    assert agent_memory.instructions("") == ""


def test_ensure_layout_creates_dir_and_index(agent_dir):
    """ensure_layout 建出 Memory/ 和空的 MEMORY.md"""
    mem_dir = agent_memory.ensure_layout(str(agent_dir))
    assert Path(mem_dir).is_dir()
    index = Path(mem_dir) / "MEMORY.md"
    assert index.exists()
    assert index.read_text(encoding="utf-8") == ""


def test_ensure_layout_is_idempotent(agent_dir):
    """重复调用不覆盖已有 MEMORY.md（手工编辑不能被冲掉）"""
    mem_dir = agent_memory.ensure_layout(str(agent_dir))
    index = Path(mem_dir) / "MEMORY.md"
    index.write_text("- [用户偏好](user.md) — 住在长沙\n", encoding="utf-8")

    again = agent_memory.ensure_layout(str(agent_dir))
    assert again == mem_dir
    assert index.read_text(encoding="utf-8") == (
        "- [用户偏好](user.md) — 住在长沙\n"
    )


def test_middleware_uses_stable_workdir(agent_dir):
    """中间件的 workdir = 智能体工作目录（稳定路径，新会话能读回旧记忆）"""
    mw = agent_memory.build_middleware(str(agent_dir))
    assert mw is not None
    assert mw._workdir == str(agent_dir)
    assert mw._memory_dir == "Memory"
    # 默认 LocalBackend（本地文件，不引向量库、不起服务）
    assert type(mw._backend).__name__ == "LocalBackend"


def test_grant_write_permission_adds_working_directory(agent_dir):
    """记忆目录进可写白名单 —— Write / Edit 才不会被拒"""
    state = AgentState(session_id="s1")
    mem_dir = agent_memory.ensure_layout(str(agent_dir))
    agent_memory.grant_write_permission(state, mem_dir)

    assert mem_dir in state.permission_context.working_directories
    entry = state.permission_context.working_directories[mem_dir]
    assert entry.path == mem_dir
    assert entry.source == "agent-memory"


def test_bind_wires_everything(agent_dir):
    """bind 一次装配齐：目录 + 中间件 + 白名单 + 提示词"""
    state = AgentState(session_id="s1")
    binding = agent_memory.bind(str(agent_dir), state)

    assert binding.memory_dir == str(agent_dir / "Memory")
    assert binding.middleware is not None
    assert binding.instructions
    assert binding.memory_dir in state.permission_context.working_directories
    # 提示词里要写明记忆目录的绝对路径
    assert binding.memory_dir in binding.instructions


def test_bind_without_agent_dir_is_noop():
    """没有智能体工作目录 → 什么都不装配（默认对话行为不变）"""
    state = AgentState(session_id="s1")
    binding = agent_memory.bind("", state)

    assert binding.memory_dir == ""
    assert binding.middleware is None
    assert binding.instructions == ""
    assert state.permission_context.working_directories == {}


def test_instructions_cover_the_convention():
    """提示词约定：frontmatter 字段 / 三段式正文 / MEMORY.md 索引行格式"""
    text = agent_memory.instructions("C:/tmp/agent_x/Memory")

    assert "Memory" in text
    # frontmatter 三个字段
    assert "name" in text
    assert "description" in text
    assert "type" in text
    # 四种类型
    for t in ("user", "feedback", "project", "reference"):
        assert t in text
    # 三段式正文
    assert "Why:" in text
    assert "How to apply:" in text
    # MEMORY.md 索引行格式
    assert "- [名字](文件名.md) — 一句话说明" in text


def test_project_backend_allows_extra_root(tmp_path):
    """backend 显式放行额外目录（记忆目录）"""
    root = tmp_path / "ws"
    root.mkdir()
    extra = tmp_path / "memory"
    extra.mkdir()

    backend = ProjectBackend(str(root), [str(extra)])
    assert backend.resolve_path(str(extra / "a.md")) == str(extra / "a.md")
    # 工作空间内的路径照旧放行
    assert backend.resolve_path(str(root / "b.md")) == str(root / "b.md")
    # 目录外的路径仍然拒绝
    with pytest.raises(WorkspaceAccessError):
        backend.resolve_path(str(tmp_path / "outside.md"))


def test_project_backend_without_extra_root_rejects(tmp_path):
    """没给 extra_roots 时，目录外的路径照旧被拒（不放宽边界）"""
    root = tmp_path / "ws"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()

    backend = ProjectBackend(str(root))
    with pytest.raises(WorkspaceAccessError):
        backend.resolve_path(str(outside / "a.md"))
