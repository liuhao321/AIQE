"""mcp_center 模块业务逻辑

MCP 存放在**当前项目工作空间**下：

    <workspace_path>/.aiqe/mcp/<mcp-name>.json

每个 MCP 一个 JSON 配置文件，格式与 Claude Code 的 mcp.json 一致：

    {
      "mcpServers": {
        "example-server": {
          "command": "npx",
          "args": ["-y", "mcp-server-example"]
        }
      }
    }

- 列表项：名称 / 类型 / 说明 / 更新时间 / 操作
  - 名称 = 文件名（去 .json）
  - 类型：配置里有 `command` → command；有 `url` → http；都没有 → unknown
  - 说明 = 服务配置里的 `description`（取不到则用根节点的 description）
  - 更新时间 = 文件 mtime
- 新增：支持两种录入方式
  - form：按表单组装（命令按空白切成 command + args；键值对 → env / headers）
  - json：直接给完整 JSON 文本（校验后落盘，服务名统一成文件名）
- 删除：整个 JSON 配置文件删掉

> MCP 本身**不入库**（配置只存在于工作空间的文件里）。
> 「绑了哪些 MCP」记在智能体中心的 `agent_configs.mcp_clients` 字段。

安全约定：
- MCP 名称即文件名 → 严格校验（禁 . / .. / 路径分隔符 / Windows 保留字符）
- 只允许写 .json 文件，解析失败的文件在列表里降级展示而不是让整个列表挂掉
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from app.core.exceptions import BizException, Conflict, NotFound
from app.modules.mcp_center import _paths as paths

# 说明文案最大长度（超出截断）
MAX_DESCRIPTION_LEN = 200

# 配置文件读取上限（字节）
MAX_FILE_BYTES = 512 * 1024

# 支持的 MCP 类型
TYPE_COMMAND = "command"
TYPE_HTTP = "http"
VALID_TYPES = (TYPE_COMMAND, TYPE_HTTP)


# ============================================================
# 文件读写
# ============================================================

def _read_text(path: Path) -> str:
    """读取文本文件（最多 MAX_FILE_BYTES 字节，utf-8 解码，失败返回空串）"""
    try:
        raw = path.read_bytes()[:MAX_FILE_BYTES]
    except OSError:
        return ""
    return raw.decode("utf-8", errors="replace")


def _read_json(path: Path) -> Optional[dict]:
    """读取 JSON 配置（不是合法对象 → 返回 None，不抛异常）"""
    text = _read_text(path)
    if not text.strip():
        return None
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None


def _mtime_ms(path: Path) -> int:
    """文件的最后修改时间（毫秒）"""
    try:
        return int(path.stat().st_mtime * 1000)
    except OSError:
        return 0


def _dump_json(data: dict) -> str:
    """序列化成格式化 JSON 文本（缩进 2、保留中文、行尾统一 \n）"""
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


# ============================================================
# 内部：解析配置
# ============================================================

def _first_server(data: Optional[dict]) -> dict:
    """从配置对象里取出「服务配置」

    - 有 `mcpServers` → 取它的第一个条目
    - 没有但根节点自带 `command` / `url` → 根节点本身就是一个服务（扁平写法）
    - 都没有 → {}
    """
    if not isinstance(data, dict):
        return {}
    servers = data.get("mcpServers")
    if isinstance(servers, dict) and servers:
        first = next(iter(servers.values()))
        return first if isinstance(first, dict) else {}
    if data.get("command") or data.get("url"):
        return data
    return {}


def _detect_type(server: dict) -> str:
    """根据服务配置判断类型：command / http / unknown"""
    if server.get("command"):
        return TYPE_COMMAND
    if server.get("url"):
        return TYPE_HTTP
    return "unknown"


def _detect_description(data: Optional[dict], server: dict) -> str:
    """说明：优先取服务配置里的 description，再退回根节点的 description"""
    for src in (server, data or {}):
        val = src.get("description") if isinstance(src, dict) else None
        if val is not None and str(val).strip():
            return str(val).strip()[:MAX_DESCRIPTION_LEN]
    return ""


def _server_command_string(server: dict) -> str:
    """把服务配置里的 command + args 拼回一串（详情页回显用）

    args 里的参数可能自带空格（如 "--path C:/Program Files/x"），
    所以编辑时若这一串没变，后端会原样保留原来的 args（见 update_mcp）。
    """
    if not isinstance(server, dict):
        return ""
    cmd = server.get("command")
    if not cmd:
        return ""
    args = server.get("args")
    if isinstance(args, list):
        return " ".join([str(cmd)] + [str(a) for a in args])
    return str(cmd)


def _server_params(server: dict) -> dict:
    """取键值对参数：命令类型 → env；http 类型 → headers"""
    if not isinstance(server, dict):
        return {}
    if server.get("command"):
        src = server.get("env")
    else:
        src = server.get("headers")
    return {str(k): ("" if v is None else str(v)) for k, v in src.items()} if isinstance(src, dict) else {}


def _server_fields(data: Optional[dict], server: dict) -> dict:
    """详情页要回显的字段：命令/地址 + 参数"""
    return {
        "command": _server_command_string(server) if server.get("command") else str(server.get("url") or ""),
        "params": _server_params(server),
    }


def _describe(file_path: Path) -> dict:
    """把一个 MCP 配置文件转成输出结构"""
    data = _read_json(file_path)
    server = _first_server(data)
    name = file_path.stem
    return {
        "name": name,
        "type": _detect_type(server),
        "description": _detect_description(data, server),
        "updatedAt": _mtime_ms(file_path),
        "path": f"{paths.AIQE_DIR_NAME}/{paths.MCP_DIR_NAME}/{file_path.name}",
        "fileName": file_path.name,
    }


# ============================================================
# 组装配置
# ============================================================

def build_config_from_form(
    name: str,
    mtype: str,
    command: str,
    pairs: Optional[dict] = None,
    description: str = "",
) -> dict:
    """按表单字段组装标准 MCP 配置

    - command 类型：
      - 启动命令按空白切成 `command` + `args`（如 `npx -y mcp-server-example`
        → command="npx"、args=["-y", "mcp-server-example"]）
      - 键值对 → `env`
    - http 类型：
      - 地址 → `url`
      - 键值对 → `headers`
    - 说明 → `description`
    """
    mtype = (mtype or TYPE_COMMAND).strip().lower()
    if mtype not in VALID_TYPES:
        raise BizException(f"不支持的 MCP 类型：{mtype}（只支持 command / http）")

    command = (command or "").strip()
    if not command:
        raise BizException("请填写启动命令" if mtype == TYPE_COMMAND else "请填写 MCP 地址")

    server: dict = {}
    if mtype == TYPE_HTTP:
        server["url"] = command
        if pairs:
            server["headers"] = dict(pairs)
    else:
        parts = command.split()
        server["command"] = parts[0]
        if len(parts) > 1:
            server["args"] = parts[1:]
        if pairs:
            server["env"] = dict(pairs)

    if description:
        server["description"] = description.strip()

    return {"mcpServers": {name: server}}


def parse_json_content(content: str, name: str) -> dict:
    """校验并规范化用户填写的 JSON 文本

    - 根节点必须是对象
    - 要么有 `mcpServers`（且只能有一个服务），要么根节点自带 `command` / `url`
    - 服务名统一改成 `name`（文件名即身份）
    """
    text = (content or "").strip()
    if not text:
        raise BizException("请填写 MCP 配置 JSON")

    try:
        data = json.loads(text)
    except ValueError as e:
        raise BizException(f"JSON 格式错误：{e}") from e
    if not isinstance(data, dict):
        raise BizException("JSON 根节点必须是对象")

    if "mcpServers" in data:
        servers = data.get("mcpServers")
        if not isinstance(servers, dict) or not servers:
            raise BizException("JSON 里的 mcpServers 必须是非空对象")
        if len(servers) > 1:
            raise BizException("一个 MCP 配置文件只能包含一个服务，请只保留一个")
        server = next(iter(servers.values()))
        if not isinstance(server, dict):
            raise BizException("JSON 里的 MCP 服务配置必须是对象")
    elif data.get("command") or data.get("url"):
        server = data
    else:
        raise BizException("JSON 中找不到 MCP 配置（需要 mcpServers，或 command / url 字段）")

    return {"mcpServers": {name: server}}


# ============================================================
# 对外业务
# ============================================================

def list_mcps(workspace_path: str) -> list[dict]:
    """列出当前项目 .aiqe/mcp 下的所有 MCP"""
    return [_describe(f) for f in paths.list_mcp_files(workspace_path)]


def get_mcp(workspace_path: str, name: str) -> dict:
    """读取单个 MCP 的完整配置（详情页回显用）"""
    if not paths.is_valid_name(name):
        raise BizException("MCP 名称不合法")
    target = paths.mcp_file(workspace_path, name)
    if not target.is_file():
        raise NotFound(f"MCP「{name}」不存在")

    data = _describe(target)
    raw = _read_text(target)
    parsed = _read_json(target)
    server = _first_server(parsed)
    # 回显字段：命令/地址 + 参数
    data.update(_server_fields(parsed, server))
    # 合法 JSON → 格式化后展示；非法 JSON → 原样展示，方便用户排查
    data["content"] = _dump_json(parsed) if parsed is not None else raw
    return data


def get_stats(workspace_path: str) -> dict:
    """当前项目的 MCP 统计（总数 + 按类型分布）"""
    items = list_mcps(workspace_path)
    stats = {"total": len(items), "command": 0, "http": 0, "unknown": 0}
    for item in items:
        t = item.get("type")
        if t in stats:
            stats[t] += 1
    return stats


def update_mcp(
    workspace_path: str,
    old_name: str,
    name: str = "",
    mtype: str = TYPE_COMMAND,
    command: str = "",
    params: Optional[dict] = None,
    description: str = "",
) -> dict:
    """保存（编辑）MCP：把配置写回 <name>.json

    - 改名（name != old_name）→ 先写新文件，再删旧文件；中途失败不会丢配置
    - 托管字段（command/args/env/url/headers/description）按新值覆盖，
      **服务配置里其它字段原样保留**（如 timeout / disabled 等自定义字段）
    - 类型切换时，另一种类型的托管字段会被清掉
    - 命令没改 → 原样保留原来的 command/args（args 里可能有空格）
    """
    if not paths.is_valid_name(old_name):
        raise BizException("MCP 名称不合法")
    target = paths.mcp_file(workspace_path, old_name)
    if not target.is_file():
        raise NotFound(f"MCP「{old_name}」不存在")

    new_name = paths.normalize_name(name or old_name)
    if not new_name:
        raise BizException("请输入 MCP 名称")
    if not paths.is_valid_name(new_name):
        raise BizException(
            "MCP 名称不合法：不能包含 / \\ : * ? \" < > | 等特殊字符，"
            "不能以 . 开头或结尾，长度需在 1-100 之间"
        )

    parsed = _read_json(target)
    if parsed is None:
        raise BizException(f"MCP「{old_name}」的配置文件不是合法 JSON，无法编辑")

    mtype = (mtype or TYPE_COMMAND).strip().lower()
    if mtype not in VALID_TYPES:
        raise BizException(f"不支持的 MCP 类型：{mtype}（只支持 command / http）")

    command = (command or "").strip()
    if not command:
        raise BizException("请填写启动命令" if mtype == TYPE_COMMAND else "请填写 MCP 地址")

    params = params or {}
    server = dict(_first_server(parsed))
    original_command = _server_command_string(server)

    # 清掉另一种类型的托管字段（类型切换时不留残渣）
    for key in (("url", "headers") if mtype == TYPE_COMMAND else ("command", "args", "env")):
        server.pop(key, None)

    if mtype == TYPE_HTTP:
        server["url"] = command
        if params:
            server["headers"] = dict(params)
        else:
            server.pop("headers", None)
    else:
        if command != original_command:
            # 命令改了 → 重新按空白切分成 command + args
            parts = command.split()
            server["command"] = parts[0]
            if len(parts) > 1:
                server["args"] = parts[1:]
            else:
                server.pop("args", None)
        # 命令没改 → 原来的 command / args 原样保留（args 里可能有空格）
        if params:
            server["env"] = dict(params)
        else:
            server.pop("env", None)

    if description:
        server["description"] = description.strip()
    else:
        server.pop("description", None)

    config = {"mcpServers": {new_name: server}}

    new_target = paths.mcp_file(workspace_path, new_name)
    renaming = new_name != old_name
    if renaming and new_target.exists():
        raise Conflict(f"MCP「{new_name}」已存在")

    try:
        new_target.parent.mkdir(parents=True, exist_ok=True)
        # 用 write_bytes 而不是 write_text：避免 Windows 上 \n 被转成 \r\n
        new_target.write_bytes(_dump_json(config).encode("utf-8"))
    except OSError as e:
        raise BizException(f"无法写入 MCP 配置：{e}") from e

    if renaming:
        try:
            target.unlink()
        except OSError as e:
            raise BizException(f"已写入新配置，但删除旧文件失败：{e}") from e

    return _describe(new_target)


def create_mcp(
    workspace_path: str,
    name: str,
    mode: str = "form",
    mtype: str = TYPE_COMMAND,
    command: str = "",
    env: Optional[dict] = None,
    description: str = "",
    content: str = "",
) -> dict:
    """新增 MCP：在 .aiqe/mcp 下新建 <name>.json

    - mode="json" → 直接用用户填写的 JSON（校验 + 规范化）
    - mode="form" → 按表单字段组装
    """
    name = paths.normalize_name(name)
    if not name:
        raise BizException("请输入 MCP 名称")
    if not paths.is_valid_name(name):
        raise BizException(
            "MCP 名称不合法：不能包含 / \\ : * ? \" < > | 等特殊字符，"
            "不能以 . 开头或结尾，长度需在 1-100 之间"
        )

    mode = (mode or "form").strip().lower()
    if mode == "json":
        config = parse_json_content(content, name)
    else:
        config = build_config_from_form(name, mtype, command, env, description)

    target = paths.mcp_file(workspace_path, name)
    if target.exists():
        raise Conflict(f"MCP「{name}」已存在")

    try:
        # 用 write_bytes 而不是 write_text：避免 Windows 上 \n 被转成 \r\n
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_dump_json(config).encode("utf-8"))
    except OSError as e:
        raise BizException(f"无法写入 MCP 配置：{e}") from e

    return _describe(target)


def delete_mcp(workspace_path: str, name: str) -> dict:
    """删除 MCP：把对应的 JSON 配置文件删掉"""
    if not paths.is_valid_name(name):
        raise BizException("MCP 名称不合法")
    target = paths.mcp_file(workspace_path, name)
    if not target.is_file():
        raise NotFound(f"MCP「{name}」不存在")

    data = _describe(target)
    try:
        target.unlink()
    except OSError as e:
        raise BizException(f"无法删除 MCP「{name}」：{e}") from e
    return data
