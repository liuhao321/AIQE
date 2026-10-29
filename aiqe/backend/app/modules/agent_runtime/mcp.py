"""把 MCP 中心的配置解析成 AgentScope 的 MCPClient

MCP 中心存的是「一个文件一个服务」：

    <workspace>/.aiqe/mcp/<name>.json

    {"mcpServers": {"<name>": {"command": "npx", "args": ["-y", "xxx"], "env": {...}}}}
    {"mcpServers": {"<name>": {"url": "https://.../mcp", "headers": {...}}}}

对应 AgentScope 的两种连接方式：

| 配置 | 连接方式 | 生命周期 |
|------|----------|----------|
| 有 `command` | STDIO | **有状态**：必须先 `connect()`，用完要 `close()`（否则子进程泄漏） |
| 有 `url` | HTTP | **无状态**：每次调用临时建会话，不用管生命周期 |

> MCP 名称可能被 MCPClient 拒绝（它的名字要拼进工具名 `mcp__{name}__{tool}`，
> 只允许 `[a-zA-Z0-9_-]`）。所以这里会把名字规整一遍。
"""
from __future__ import annotations

import json
import logging
import re

from agentscope.mcp import HttpMCPConfig, MCPClient, StdioMCPConfig

from app.core.exceptions import BizException
from app.modules.mcp_center import service as mcp_service

logger = logging.getLogger("app.agent_runtime.mcp")

# MCPClient 的名字会拼进工具名，只允许字母 / 数字 / 下划线 / 连字符
_UNSAFE_CHARS_RE = re.compile(r"[^a-zA-Z0-9_-]")

# 规整后的名字长度上限
_MAX_NAME_LEN = 64


def _client_name(raw: str, used: set[str]) -> str:
    """把 MCP 名称规整成 MCPClient 能接受的名字（并保证不重名）

    非法字符换成 `_`；空名兜底成 `mcp`；重名追加 `_2` / `_3`。
    """
    name = _UNSAFE_CHARS_RE.sub("_", raw or "").strip("_")
    if not name:
        name = "mcp"
    name = name[:_MAX_NAME_LEN]

    candidate = name
    index = 2
    while candidate in used:
        suffix = f"_{index}"
        candidate = name[: _MAX_NAME_LEN - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def parse_server(workspace_path: str, name: str) -> dict | None:
    """读 MCP 中心的配置，返回「服务配置」字典

    读不到 / 不是合法 JSON / 没有服务配置 → None（调用方跳过这个 MCP）。
    """
    try:
        item = mcp_service.get_mcp(workspace_path, name)
    except BizException:
        return None

    try:
        data = json.loads(item.get("content") or "")
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None

    servers = data.get("mcpServers")
    if isinstance(servers, dict) and servers:
        server = next(iter(servers.values()))
        return server if isinstance(server, dict) else None
    return None


def build_client(workspace_path: str, name: str, used: set[str]) -> MCPClient | None:
    """按 MCP 中心的配置构造一个 MCPClient（配置不可用 → None）"""
    server = parse_server(workspace_path, name)
    if not server:
        return None

    client_name = _client_name(name, used)
    command = str(server.get("command") or "").strip()
    url = str(server.get("url") or "").strip()

    if command:
        args = server.get("args")
        env = server.get("env")
        config = StdioMCPConfig(
            command=command,
            args=[str(a) for a in args] if isinstance(args, list) else None,
            env=(
                {str(k): str(v) for k, v in env.items()}
                if isinstance(env, dict)
                else None
            ),
        )
        # STDIO 必须是有状态的：构造 Toolkit 之前要先 connect
        return MCPClient(name=client_name, is_stateful=True, mcp_config=config)

    if url:
        headers = server.get("headers")
        config = HttpMCPConfig(
            url=url,
            headers=(
                {str(k): str(v) for k, v in headers.items()}
                if isinstance(headers, dict)
                else None
            ),
        )
        # HTTP 走无状态模式：不用 connect / close，省掉一轮生命周期管理
        return MCPClient(name=client_name, is_stateful=False, mcp_config=config)

    return None


async def build_mcp_clients(
    workspace_path: str,
    names: list[str],
) -> tuple[list[MCPClient], list[str]]:
    """按绑定的 MCP 名称列表构造客户端

    Args:
        workspace_path: 项目工作空间（MCP 配置都在 `<ws>/.aiqe/mcp/` 下）
        names: 智能体绑定的 MCP 名称列表

    Returns:
        (clients, missing)
        - clients：构造成功的客户端（STDIO 的**已经连上了**）
        - missing：配置读不到 / 不合法 / 连不上的名称
    """
    clients: list[MCPClient] = []
    missing: list[str] = []
    used: set[str] = set()

    for name in names:
        client = build_client(workspace_path, name, used)
        if client is None:
            missing.append(name)
            logger.warning("[agent_runtime] MCP 配置不可用，已跳过：%s", name)
            continue

        if client.is_stateful:
            try:
                await client.connect()
            except Exception as e:  # noqa: BLE001 - 第三方客户端的异常类型不固定
                missing.append(name)
                logger.warning("[agent_runtime] MCP 连接失败，已跳过：%s（%s）", name, e)
                continue

        clients.append(client)

    return clients, missing


async def close_clients(clients: list[MCPClient]) -> None:
    """关闭 MCP 客户端

    只有有状态的（STDIO）需要关 —— 它会起一个子进程，不关就会一直挂着。
    """
    for client in clients or []:
        if not client.is_stateful:
            continue
        try:
            await client.close()
        except Exception as e:  # noqa: BLE001 - 关不掉也不该让整轮对话挂掉
            logger.warning("[agent_runtime] 关闭 MCP 失败：%s（%s）", client.name, e)
