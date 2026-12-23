"""chat 模块测试：知识库选择 + 自动注入（knowledge_paths）

覆盖：
- resolve_folders：正常路径 / 空串=根目录 / 嵌套路径 / 路径穿越被跳过 /
  绝对路径被跳过 / 不存在被跳过 / 传文件不是文件夹被跳过 / 重复去重 /
  知识库根不存在时返回空且不建目录
- build_injection：格式（编号 + 路径 + 结尾那句）/ 空列表返回空串
- 端到端：带 knowledge_paths 发消息 → 智能体收到的消息里有注入块；
  不带 → 消息原样（行为不变）
- 鉴权：不带 token → 401
"""
from pathlib import Path

import pytest
from agentscope.message import TextBlock

from app.modules.chat import service
from app.modules.knowledge_context import service as knowledge_context

from .test_chat import FakeChatModel


# ============================================================
# 辅助
# ============================================================

@pytest.fixture
def fake_model(monkeypatch):
    """把 service 里用到的 build_model 换成假的模型"""
    model = FakeChatModel()
    monkeypatch.setattr(service, "build_model", lambda stream=False, config=None: model)
    return model


@pytest.fixture
def project(client, auth_header, tmp_path):
    """建一个测试项目，工作空间指向 tmp_path，并在里面铺一棵知识库"""
    ws = tmp_path / "知识库对话项目"
    r = client.post(
        "/api/projects",
        json={"name": "知识库对话项目"},
        headers=auth_header,
    )
    assert r.status_code == 200, r.text

    kb = ws / "AI-知识库"
    (kb / "需求文档知识库").mkdir(parents=True)
    (kb / "需求文档知识库" / "需求.md").write_text("需求内容", encoding="utf-8")
    (kb / "接口文档知识库" / "子目录").mkdir(parents=True)
    (kb / "接口文档知识库" / "接口.md").write_text("接口内容", encoding="utf-8")
    (kb / "README.md").write_text("说明", encoding="utf-8")

    return {"id": r.json()["data"]["id"], "workspace": ws, "kb": kb}


def _sent_texts(model) -> list[str]:
    """取出假模型收到的所有文本块

    兼容两种入参结构：agentscope 新版按「调用」分组（call 是消息列表），
    旧版是「消息列表」直接摊平。
    """
    out: list[str] = []
    for call in model.calls:
        msgs = call if isinstance(call, list) else [call]
        for msg in msgs:
            content = getattr(msg, "content", [])
            if isinstance(content, str):
                out.append(content)
                continue
            for block in content:
                if isinstance(block, TextBlock):
                    out.append(block.text)
    return out


# ============================================================
# resolve_folders
# ============================================================

def test_resolve_folders_normal_path(project):
    """正常路径 → 解析成绝对路径"""
    out = knowledge_context.resolve_folders(
        str(project["workspace"]), ["需求文档知识库"],
    )
    assert len(out) == 1
    assert out[0]["name"] == "需求文档知识库"
    assert out[0]["path"] == "需求文档知识库"
    assert out[0]["absPath"].endswith("AI-知识库/需求文档知识库")
    # 统一正斜杠
    assert "\\" not in out[0]["absPath"]


def test_resolve_folders_empty_path_is_kb_root(project):
    """空串 = 知识库根目录（整个知识库）"""
    out = knowledge_context.resolve_folders(str(project["workspace"]), [""])
    assert len(out) == 1
    assert out[0]["path"] == ""
    assert out[0]["absPath"].endswith("AI-知识库")


def test_resolve_folders_nested_path(project):
    """嵌套路径 → 解析到那一层"""
    out = knowledge_context.resolve_folders(
        str(project["workspace"]), ["接口文档知识库/子目录"],
    )
    assert len(out) == 1
    assert out[0]["absPath"].endswith("AI-知识库/接口文档知识库/子目录")


def test_resolve_folders_multiple_paths(project):
    """多个文件夹 → 都解析出来，顺序保持"""
    out = knowledge_context.resolve_folders(
        str(project["workspace"]), ["需求文档知识库", "接口文档知识库"],
    )
    assert [f["name"] for f in out] == ["需求文档知识库", "接口文档知识库"]


def test_resolve_folders_rejects_traversal(project):
    """.. 目录穿越 → 跳过，不抛异常"""
    out = knowledge_context.resolve_folders(
        str(project["workspace"]), ["../项目外目录"],
    )
    assert out == []


def test_resolve_folders_rejects_absolute_path(project):
    """绝对路径 → 跳过"""
    out = knowledge_context.resolve_folders(
        str(project["workspace"]), ["C:/Windows/System32"],
    )
    assert out == []


def test_resolve_folders_skips_missing(project):
    """不存在的路径 → 跳过"""
    out = knowledge_context.resolve_folders(
        str(project["workspace"]), ["根本没有这个库"],
    )
    assert out == []


def test_resolve_folders_skips_file(project):
    """指向文件（不是文件夹）→ 跳过"""
    out = knowledge_context.resolve_folders(
        str(project["workspace"]), ["README.md"],
    )
    assert out == []


def test_resolve_folders_dedupes(project):
    """重复路径 → 只保留一次"""
    out = knowledge_context.resolve_folders(
        str(project["workspace"]), ["需求文档知识库", "需求文档知识库"],
    )
    assert len(out) == 1


def test_resolve_folders_no_kb_root_returns_empty(tmp_path):
    """知识库根不存在 → 返回空列表，且**不创建**它"""
    ws = tmp_path / "知识库对话项目"
    out = knowledge_context.resolve_folders(str(ws), ["需求文档知识库"])
    assert out == []
    assert not (ws / "AI-知识库").exists()


def test_resolve_folders_without_workspace_returns_empty():
    """没有工作空间 → 空列表"""
    assert knowledge_context.resolve_folders("", ["需求文档知识库"]) == []
    assert knowledge_context.resolve_folders("D:/x", []) == []


def test_resolve_folders_limits_count(project):
    """超过上限的路径不处理（防提示词被撑爆）"""
    many = [f"目录{i}" for i in range(knowledge_context.MAX_KB_FOLDERS + 5)]
    out = knowledge_context.resolve_folders(str(project["workspace"]), many)
    # 目录都不存在 → 结果为空；关键是没报错、没越界
    assert out == []


# ============================================================
# build_injection
# ============================================================

def test_build_injection_format(project):
    """注入指令的格式：编号 + 路径 + 结尾那句"""
    folders = knowledge_context.resolve_folders(
        str(project["workspace"]), ["需求文档知识库", "接口文档知识库"],
    )
    text = knowledge_context.build_injection(folders)
    assert "任务执行需要参考以下知识库内容：" in text
    assert "1. " in text and "2. " in text
    assert "需求文档知识库" in text
    assert "接口文档知识库" in text
    assert "请优先读取并依据上述知识库中的相关内容完成任务；引用结论时注明来源文件。" in text


def test_build_injection_empty_returns_empty_string():
    """没选知识库 → 空串（= 不注入）"""
    assert knowledge_context.build_injection([]) == ""


# ============================================================
# 端到端
# ============================================================

def test_chat_with_knowledge_paths_injects(client, auth_header, fake_model, project):
    """带 knowledge_paths → 智能体收到的消息里有注入块"""
    r = client.post(
        "/api/chat",
        json={
            "message": "帮我梳理一下登录需求",
            "project_id": project["id"],
            "knowledge_paths": ["需求文档知识库"],
        },
        headers=auth_header,
    )
    assert r.json()["ok"] is True, r.text

    texts = _sent_texts(fake_model)
    joined = "\n".join(texts)
    assert "帮我梳理一下登录需求" in joined
    assert "任务执行需要参考以下知识库内容：" in joined
    assert "需求文档知识库" in joined
    assert "请优先读取并依据上述知识库中的相关内容完成任务" in joined


def test_chat_without_knowledge_paths_unchanged(client, auth_header, fake_model, project):
    """不带 knowledge_paths → 消息原样，行为不变"""
    client.post(
        "/api/chat",
        json={
            "message": "帮我梳理一下登录需求",
            "project_id": project["id"],
        },
        headers=auth_header,
    )
    joined = "\n".join(_sent_texts(fake_model))
    assert "帮我梳理一下登录需求" in joined
    assert "任务执行需要参考以下知识库内容" not in joined


def test_chat_with_invalid_knowledge_paths_still_works(client, auth_header, fake_model, project):
    """知识库路径非法 → 跳过注入，对话照常"""
    r = client.post(
        "/api/chat",
        json={
            "message": "你好",
            "project_id": project["id"],
            "knowledge_paths": ["../../Windows/System32"],
        },
        headers=auth_header,
    )
    assert r.json()["ok"] is True, r.text
    joined = "\n".join(_sent_texts(fake_model))
    assert "你好" in joined
    assert "任务执行需要参考以下知识库内容" not in joined


def test_chat_knowledge_without_project_unchanged(client, auth_header, fake_model):
    """没有项目（没有工作空间）→ 不注入"""
    r = client.post(
        "/api/chat",
        json={"message": "你好", "knowledge_paths": ["需求文档知识库"]},
        headers=auth_header,
    )
    assert r.json()["ok"] is True, r.text
    joined = "\n".join(_sent_texts(fake_model))
    assert "任务执行需要参考以下知识库内容" not in joined


def test_chat_stream_with_knowledge_paths_injects(client, auth_header, monkeypatch, project):
    """流式接口同样注入"""
    model = FakeChatModel(reply="好的", stream=True, chunks=["好", "的"])
    monkeypatch.setattr(service, "build_model", lambda stream=False, config=None: model)

    r = client.post(
        "/api/chat/stream",
        json={
            "message": "看下接口文档",
            "project_id": project["id"],
            "knowledge_paths": ["接口文档知识库"],
        },
        headers=auth_header,
    )
    assert r.status_code == 200
    joined = "\n".join(_sent_texts(model))
    assert "任务执行需要参考以下知识库内容：" in joined
    assert "接口文档知识库" in joined


def test_chat_knowledge_requires_login(client, fake_model):
    """未登录 → 401"""
    r = client.post(
        "/api/chat",
        json={"message": "你好", "knowledge_paths": ["需求文档知识库"]},
    )
    assert r.status_code == 401
    assert r.json()["ok"] is False


def test_chat_knowledge_paths_too_many(client, auth_header, fake_model):
    """knowledge_paths 超上限 → 422"""
    r = client.post(
        "/api/chat",
        json={
            "message": "你好",
            "knowledge_paths": [f"目录{i}" for i in range(30)],
        },
        headers=auth_header,
    )
    assert r.status_code == 422
    assert r.json()["ok"] is False
