"""动态方法执行（Phase 3 关键设计）。

本文件合并了原 2 个文件的职责：
  - dynamic_runner.py  子进程入口（stdin/stdout JSON 协议，`main()` 函数）
  - dynamic_tool.py    agentscope ToolBase 包装（`DynamicFunctionTool`）+ 同步入口
                       （`call_dynamic_func_subprocess`）+ debug 透传（`set_dynamic_debug`）

为什么不直接让 LLM 拼 `python -c "from ...; execute()"` 的 shell 命令？
  - Windows cmd.exe 对 JSON 引号 / 中文路径 / 转义的处理经常出错（不可复现）
  - LLM 拼 shell 命令会把动态函数目录、文件名等暴露在 prompt 里，泄露代码细节
  - 用 subprocess + stdin/stdout JSON 完全可控，跨平台一致

工作方式：
  1. Tool 接收 func_code + project_dir + context（env vars）三个参数
  2. 通过 subprocess.run 启动 `python -m aiqe_test_runner.dynamic_function`
  3. 通过 stdin 传 JSON payload（包含 func_code / project_dir / _context）
  4. 从 stdout 读 JSON 解析结果
  5. 把 result dict 包成 ToolChunk 返回给 Agent

协议（输入 JSON）：
  {
    "project_dir": "<项目根目录，含 AI-动态函数管理/>",
    "func_code": "<AIQE_DYNAMIC_FUNCTION_META 注释里的 function_code>",
    "_context": "<可选：JSON 字符串，包含 env vars + 上游任务输出键值对，"
                 "业务函数通过 kwargs.get('_context', '') 拿到>"
  }

协议（输出 JSON）：
  成功：
    {"ok": true, "result": {"key1": "value1", ...}, "context_provided": <bool>}
  失败：
    {"ok": false, "error": "<错误信息>"}

两个调用入口：
  | 入口                                | 用途                            | 协议          |
  | DynamicFunctionTool.call(...)      | 给 Agent（LLM）调              | async + ToolChunk |
  | call_dynamic_func_subprocess(...)  | 给 runner.py 内部调            | 同步 + dict      |

为什么两个？因为 runner.build_execution_context 在 agentscope 的 reply_stream
里跑（已有 event loop），用 asyncio.run 会爆
「cannot be called from a running event loop」，所以同步版本必须直接调
subprocess.run。
"""

from __future__ import annotations

import importlib.util
import json
import os as _os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

# agentscope 的 ToolBase 在很多子模块里要用（Tool 包装 + ToolChunk 返回类型）；
# 顶层导入即可，无循环依赖（dynamic_function.py 不被 agentscope 内部反向 import）。
from agentscope.tool import ToolBase, ToolChunk


# ===========================================================================
# 一、子进程入口（main()）—— `python -m aiqe_test_runner.dynamic_function` 触发
# ===========================================================================

# AIQE_DYNAMIC_FUNCTION_META 注释行：# AIQE_DYNAMIC_FUNCTION_META {"function_code": "...", ...}
_META_LINE_RE = re.compile(r"^\s*#\s*AIQE_DYNAMIC_FUNCTION_META\s+(\{.*\})\s*$")


def _emit(obj: dict) -> None:
    """把结果 dict 写到 stdout。"""
    sys.stdout.write(json.dumps(obj, ensure_ascii=False))
    sys.stdout.flush()


def _read_stdin_json() -> dict:
    """从 stdin 读完整 JSON。"""
    raw = sys.stdin.read()
    if not raw.strip():
        raise ValueError("stdin 为空；DynamicFunctionTool 应该通过 stdin 传 JSON")
    return json.loads(raw)


def _find_func_file(project_dir: Path, func_code: str) -> Path:
    """扫 AI-动态函数管理/ 下所有 .py，按顶部 AIQE_DYNAMIC_FUNCTION_META 注释定位。"""
    func_root = project_dir / "AI-动态函数管理"
    if not func_root.is_dir():
        raise FileNotFoundError(f"找不到动态函数目录：{func_root}")

    for p in func_root.rglob("*.py"):
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        first_line = text.split("\n", 1)[0]
        m = _META_LINE_RE.match(first_line)
        if not m:
            continue
        try:
            meta = json.loads(m.group(1))
        except json.JSONDecodeError:
            continue
        if meta.get("function_code") == func_code:
            return p

    raise FileNotFoundError(
        f"在 {func_root} 下找不到 func_code={func_code!r} 的 .py 文件"
    )


def _execute(path: Path, context_str: str = "") -> dict:
    """importlib 加载 path 并调用 execute(**{"_context": context_str})，返回结果 dict。

    context_str 设计：
      - 业务函数按 aiqe-dynamic-function-generator Skill 规范：
          _context_str = kwargs.get("_context", "")
          context = json.loads(_context_str) if _context_str else {}
      - 我们把 runner 注入的 env_vars（或 env_vars + 上游 task 输出）打包成
        JSON 串传给业务函数；context_str="" 表示"安全上下文（无 env vars）"
      - 兼容老函数：老函数不读 _context，照常执行
    """
    spec = importlib.util.spec_from_file_location(f"_aiqe_dyn_{path.stem}", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载 spec：{path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    if not hasattr(mod, "execute"):
        raise AttributeError(f"{path.name} 里没有 execute(**kwargs) 函数")

    result = mod.execute(_context=context_str)
    if not isinstance(result, dict):
        raise TypeError(
            f"{path.name}::execute() 必须返回 dict，实际返回 {type(result).__name__}"
        )
    return result


def main() -> int:
    """子进程入口：读 stdin → 执行 → 写 stdout / stderr → 返回 exit code。"""
    try:
        payload = _read_stdin_json()
    except Exception as e:
        _emit({"ok": False, "error": f"stdin JSON 解析失败：{e}"})
        return 2

    project_dir_str = payload.get("project_dir")
    func_code = payload.get("func_code")
    if not project_dir_str or not func_code:
        _emit({"ok": False, "error": "缺少 project_dir / func_code"})
        return 2

    # _context 是可选的 JSON 串（runner 注入的 env vars + 上游任务输出）
    context_str = payload.get("_context", "")
    if context_str is None:
        context_str = ""
    if not isinstance(context_str, str):
        _emit({"ok": False, "error": "_context 必须是 JSON 字符串，实际为 " + type(context_str).__name__})
        return 2

    project_dir = Path(project_dir_str).expanduser().resolve()
    try:
        path = _find_func_file(project_dir, func_code)
    except Exception as e:
        _emit({"ok": False, "error": str(e)})
        return 1

    try:
        result = _execute(path, context_str)
    except Exception as e:
        _emit({"ok": False, "error": f"execute() 抛异常：{e}"})
        return 1

    _emit({
        "ok": True,
        "result": result,
        "context_provided": bool(context_str),
    })
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as e:
        # 兜底：万一来不及写 stdout 就崩了，至少让父进程看到错误
        sys.stderr.write(f"dynamic_function 内部崩溃：{e}\n")
        sys.stderr.flush()
        raise


# ===========================================================================
# 二、Tool 包装（DynamicFunctionTool）+ 同步入口（call_dynamic_func_subprocess）
# ===========================================================================
#
# 模块级 _DEBUG_ENABLED：
#   runner.run_plan_stream 在跑前调 set_dynamic_debug(progress.debug_enabled)
#   Tool.call 走 agentscope 的 tool 执行线程，没有 progress 实例，只能通过
#   这个模块级 flag 决定要不要打 debug 日志。
#
#   跨进程传递：set_dynamic_debug() 同时写环境变量 AIQE_DYNAMIC_DEBUG=1，
#   子进程 import 这个模块时从 env 读出来，避免「父进程设了 / 子进程看不到」。
#
#   注：子进程里的 _DEBUG_ENABLED 暂未在 main() / _execute() 里使用——目前
#   debug 日志只在父进程的 _run_subprocess_sync 里打；保留这个 flag 是为
#   未来在子进程里也加调试输出用。

_DEBUG_ENABLED = _os.environ.get("AIQE_DYNAMIC_DEBUG") == "1"


def set_dynamic_debug(enabled: bool) -> None:
    """设置动态函数子进程 debug 模式（runner 在启动前调一次）。

    双写：模块级 _DEBUG_ENABLED（父进程当前进程）+ 环境变量 AIQE_DYNAMIC_DEBUG
    （子进程 import 时从这个 env 读，保证 Tool.call 子进程也能开 debug）。
    """
    global _DEBUG_ENABLED
    _DEBUG_ENABLED = bool(enabled)
    if enabled:
        _os.environ["AIQE_DYNAMIC_DEBUG"] = "1"
    else:
        _os.environ.pop("AIQE_DYNAMIC_DEBUG", None)


def _err_chunk(error_msg: str) -> ToolChunk:
    """包一个错误 ToolChunk（保持 JSON 协议兼容）。"""
    from agentscope.message import TextBlock, ToolResultState
    return ToolChunk(
        content=[TextBlock(text=json.dumps(
            {"ok": False, "error": error_msg},
            ensure_ascii=False,
        ))],
        state=ToolResultState.ERROR,
        is_last=True,
    )


class DynamicFunctionParams(BaseModel):
    """Tool 输入参数 schema。

    说明：
      - func_code 必填，对应 .py 顶部 AIQE_DYNAMIC_FUNCTION_META 里的 function_code
      - project_dir 必填，含 AI-动态函数管理/ 子目录的项目根
      - context 可选，runner 会把当前流程的 env vars（+ 已收集的上游输出）打包成
        JSON 串塞进 stdin 的 _context 字段；业务函数通过
        `kwargs.get("_context", "")` 拿到原始 JSON 串，自行 json.loads
    """

    func_code: str = Field(description="动态函数的 function_code（.py 顶部 AIQE_DYNAMIC_FUNCTION_META 里的 function_code 字段）")
    project_dir: str = Field(description="项目工作目录（含 AI-动态函数管理/ 子目录）")
    context: dict[str, Any] = Field(
        default_factory=dict,
        description="运行时上下文（env vars + 上游任务输出），会被序列化成 JSON 串注入业务函数的 kwargs['_context']",
    )


class DynamicFunctionTool(ToolBase):
    """agentscope 2.0 ToolBase 子类：把动态函数调用包装成标准 Tool。

    工具名 `run_dynamic_function` 与 aiqe-dynamic-function-generator Skill 描述一致。
    内部走独立 Python 子进程，避免 LLM 拼 shell 命令在 Windows 上的引号 / 中文路径坑。

    子类必须 override：
      - call(**kwargs) → ToolChunk：业务逻辑入口
      - check_permissions(tool_input, context) → PermissionDecision：@abstractmethod，
        即使 PermissionMode.BYPASS 模式不调用也必须实现，否则类无法实例化
    """

    # ToolBase 必需的属性
    name: str = "run_dynamic_function"
    description: str = (
        "执行 AIQE 项目里的动态函数。\n"
        "用法：传入 func_code（在 .py 顶部 AIQE_DYNAMIC_FUNCTION_META 注释里的 function_code 字段）"
        "、project_dir（含 AI-动态函数管理/ 子目录的项目根）、context（dict 形式的运行时上下文，"
        "通常是 env vars + 上游任务输出键值对，runner 会自动注入）。\n"
        "返回值：execute() 的 dict 结果。\n"
        "注意：本工具走独立 Python 子进程执行，绝对不要用 bash 调 python 命令模拟此功能；"
        "context 不需要自己填，runner 会按 plan.environmentKey 注入 AI-环境变量/<env>/env_var.yaml。"
    )
    input_schema: dict[str, Any] = DynamicFunctionParams.model_json_schema()
    is_read_only: bool = False           # 动态函数可能改外部状态（生成时间戳等）
    is_concurrency_safe: bool = True     # 子进程独立，互不干扰，可并发
    is_external_tool: bool = False
    is_state_injected: bool = False
    is_mcp: bool = False
    mcp_name: str | None = None

    def __init__(self) -> None:
        """显式调 super().__init__() 初始化 middleware 链。"""
        super().__init__()

    async def check_permissions(self, tool_input: dict[str, Any], context: Any) -> Any:
        """权限检查（@abstractmethod 必须实现）。

        runner.py 已经设 PermissionMode.BYPASS，这一层在我们的运行时根本不调用。
        实现成 PASSTHROUGH 让 engine 自己继续 rule matching。
        """
        from agentscope.permission import PermissionBehavior, PermissionDecision
        func_code = tool_input.get("func_code", "?")
        return PermissionDecision(
            behavior=PermissionBehavior.PASSTHROUGH,
            message=f"Execute dynamic function: {func_code}",
        )

    async def call(self, **kwargs: Any) -> ToolChunk:
        """Tool 入口：启动子进程跑 dynamic_function.main()。

        子进程用 sys.executable + -m aiqe_test_runner.dynamic_function 启动，
        完全不走 shell。中文路径 / 引号 / JSON 转义全部在 Python 层面处理。
        """
        func_code = kwargs.get("func_code", "")
        project_dir = kwargs.get("project_dir", "")
        context = kwargs.get("context") or {}
        if not isinstance(context, dict):
            return _err_chunk(
                f"context 必须是 dict，实际为 {type(context).__name__}"
            )

        if not func_code or not project_dir:
            return _err_chunk("缺少 func_code / project_dir")

        payload_dict: dict[str, Any] = {
            "func_code": func_code,
            "project_dir": project_dir,
        }
        if context:
            payload_dict["_context"] = json.dumps(context, ensure_ascii=False)

        try:
            parsed = _run_subprocess_sync(
                json.dumps(payload_dict, ensure_ascii=False),
                timeout=30,
            )
        except subprocess.TimeoutExpired:
            return _err_chunk("动态函数执行超时（30s）")
        except Exception as e:
            return _err_chunk(f"启动子进程失败：{e}")

        if "ok" not in parsed:
            return _err_chunk(
                f"子进程响应缺 ok 字段：{json.dumps(parsed, ensure_ascii=False)[:200]}"
            )

        from agentscope.message import TextBlock, ToolResultState
        state = ToolResultState.SUCCESS if parsed.get("ok") else ToolResultState.ERROR
        return ToolChunk(
            content=[TextBlock(text=json.dumps(parsed, ensure_ascii=False))],
            state=state,
            is_last=True,
        )


def _run_subprocess_sync(payload: str, *, timeout: int = 30) -> dict:
    """同步跑子进程（不经过 asyncio）。用于在已经有 event loop 的地方（比如
    agentscope 的 reply_stream 里）调动态函数，避开 asyncio.run 报错。

    payload 是完整的 stdin JSON 字符串（已含 func_code / project_dir / _context）。

    debug 行为：模块级 _DEBUG_ENABLED=True 时，打印：
      - payload 长度 + func_code / project_dir 摘要（不打印完整 _context 内容避免污染）
      - 子进程耗时（毫秒）
      - returncode / stdout 长度 / stderr 完整内容
      - 失败时附加 stdout 头部 200 字
    """
    try:
        if _DEBUG_ENABLED:
            try:
                parsed_payload = json.loads(payload)
                meta = (
                    f"func_code={parsed_payload.get('func_code')} "
                    f"project_dir={parsed_payload.get('project_dir')} "
                    f"_context_len={len(parsed_payload.get('_context', '') or '')}"
                )
            except Exception:
                meta = f"payload_len={len(payload)}"
            print(
                f"[debug][dynamic_function] >>> 子进程启动 {meta}",
                file=sys.stderr, flush=True,
            )

        t0 = datetime.now()
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", "-m", "aiqe_test_runner.dynamic_function"],
            input=payload.encode("utf-8"),
            capture_output=True,
            timeout=timeout,
        )
        elapsed_ms = int((datetime.now() - t0).total_seconds() * 1000)
    except subprocess.TimeoutExpired:
        if _DEBUG_ENABLED:
            print(
                f"[debug][dynamic_function] !!! 子进程超时（>{timeout}s）",
                file=sys.stderr, flush=True,
            )
        return {"ok": False, "error": f"动态函数执行超时（{timeout}s）"}
    except Exception as e:
        if _DEBUG_ENABLED:
            print(
                f"[debug][dynamic_function] !!! 启动子进程失败：{type(e).__name__}: {e}",
                file=sys.stderr, flush=True,
            )
        return {"ok": False, "error": f"启动子进程失败：{e}"}

    stdout = proc.stdout.decode("utf-8", errors="replace").strip()
    stderr = proc.stderr.decode("utf-8", errors="replace").strip()

    if _DEBUG_ENABLED:
        print(
            f"[debug][dynamic_function] <<< 子进程返回 rc={proc.returncode} "
            f"elapsed={elapsed_ms}ms stdout_len={len(stdout)} stderr_len={len(stderr)}",
            file=sys.stderr, flush=True,
        )
        if stderr:
            print(
                f"[debug][dynamic_function]     stderr: {stderr[:500]}",
                file=sys.stderr, flush=True,
            )

    if not stdout:
        return {"ok": False, "error": f"子进程无 stdout 输出；stderr={stderr or '(empty)'}"}

    try:
        return json.loads(stdout)
    except json.JSONDecodeError as e:
        return {"ok": False, "error": f"子进程 stdout 不是合法 JSON：{e}; raw={stdout[:200]}"}


def call_dynamic_func_subprocess(
    func_code: str,
    project_dir: str,
    *,
    env_vars: dict[str, Any] | None = None,
    timeout: int = 30,
) -> dict:
    """同步入口（runner.py 在自己的进程里直接调用，不经过 agentscope Tool）。

    跟 Tool.call() 的区别：
      - Tool.call() 走 asyncio + LLM 工具协议，返回 ToolChunk
      - 本函数是 runner 的内部入口，返回 Python dict（解析过的），完全同步

    用法：
      # 老用法（不传 env_vars，向后兼容）：context 字段不写，老动态函数照常跑
      result = call_dynamic_func_subprocess('generate_nickname', '/path/to/project')

      # 新用法（按 Skill 规范注入 env vars + 上游输出）：
      result = call_dynamic_func_subprocess(
          'get_login_credentials',
          '/path/to/project',
          env_vars={"TEST_PHONE_NUMBER": "13800138001", "TEST_PASSWORD": "123456"},
      )

    debug 行为：由 set_dynamic_debug(True) 开启（runner.run_plan_stream 在跑前调）。

    返回 dict 总是带 "ok" 字段（True / False）。
    失败抛 RuntimeError(message=parsed['error'])；成功返回 parsed['result']。
    """
    payload_dict: dict[str, Any] = {
        "func_code": func_code,
        "project_dir": project_dir,
    }
    if env_vars:
        payload_dict["_context"] = json.dumps(env_vars, ensure_ascii=False)

    parsed = _run_subprocess_sync(
        json.dumps(payload_dict, ensure_ascii=False),
        timeout=timeout,
    )
    if not parsed.get("ok"):
        raise RuntimeError(parsed.get("error") or "动态函数执行失败")
    return parsed.get("result") or {}