"""CLI 入口（Phase 5：loop + pytest + allure）。

子命令：
- run --project-dir <DIR> --plan-id <ID> [--system-prompt <TEXT>]
      按 task 循环执行 flow（loop 模式）
- test --project <DIR> --plan <ID> [--alluredir <DIR>] [--headed]
       集成 pytest + allure，自动生成 test_*.py + allure-results + HTML 报告
- chat <prompt>    Phase 2 兼容：直接对话
- smoke            冒烟测试

全局参数：
- --skills-dir <PATH>   可重复，加载本地 skill 目录
- --system-prompt <T>   追加到 Agent system_prompt 末尾（run / chat / test 都可用）
- --debug               内部异常打印完整堆栈

5.0 变化：
  - 新增 `test` 子命令：pytest 集成 + allure 报告
  - run 沿用 4.0 loop 模式，不变
  - 命令路由表 _HANDLERS 加 test
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .agent import stream as agent_stream
from .errors import CliError, ProjectDirNotFound
from .runner import ProgressLogger, run_plan

# stdout/stderr 统一 UTF-8（兼容 Windows GBK 默认）
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        pass


# ===========================================================================
# 一、argparse 解析器
# ===========================================================================


def build_parser() -> argparse.ArgumentParser:
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument(
        "--skills-dir",
        action="append",
        default=argparse.SUPPRESS,
        metavar="PATH",
        help="加载一个本地 skill 目录（可重复）。",
    )
    shared.add_argument(
        "--system-prompt",
        default=argparse.SUPPRESS,
        metavar="TEXT",
        help="追加到 Agent system_prompt 末尾（给当前 run / chat 加额外要求）。",
    )
    shared.add_argument(
        "--debug", action="store_true", default=argparse.SUPPRESS,
        help="调试模式：内部异常打印完整堆栈",
    )

    parser = argparse.ArgumentParser(
        prog="aiqe-test-runner",
        description=(
            "命令行驱动的 AI 测试执行器（AgentScope）。\n"
            "Phase 4：按 flow 循环执行（loop 模式）—— 每个 task 单独一次 Agent 调用，"
            "失败快速终止。"
        ),
        parents=[shared],
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="<command>")

    # ---- run ----
    run_p = sub.add_parser(
        "run",
        help="按 --project-dir + --plan-id 循环执行一个测试计划（loop 模式）",
        description=(
            "加载测试计划 → 解析 plan / flow / case / 动态函数 → "
            "构造 Agent → 按 task 循环跑（每个 task 一次 UserMsg）。\n"
            "失败快速终止（fail-fast）：第一个 FAIL task 立即停止 flow。\n"
            "dynamic-function 类型的 task 在加载阶段由子进程执行，"
            "api / web / app 类型的 task 由 Agent 通过 curl / aiqe-web-cli / aiqe-android-cli 执行。"
        ),
        parents=[shared],
    )
    run_p.add_argument(
        "--project-dir", required=True, metavar="DIR",
        help="项目工作目录（包含 AI-自动化测试计划/ 等子目录）",
    )
    run_p.add_argument(
        "--plan-id", required=True, metavar="ID",
        help="测试计划 ID 或目录名（支持后缀模糊匹配）",
    )

    # ---- chat ----
    chat_p = sub.add_parser(
        "chat",
        help="直接跟 AI 聊（Phase 2 兼容，不加载测试计划）",
        parents=[shared],
    )
    chat_p.add_argument("prompt", help="发给 Agent 的用户消息")

    # ---- test ----
    test_p = sub.add_parser(
        "test",
        help="按 --project + --plan 跑测试并生成 pytest + allure 报告（5.0 新增）",
        description=(
            "1. 加载 plan + 每个 flow 解析\n"
            "2. 在 report_dir 下生成 test_<plan-id>.py（每个 flow 一个 pytest case）\n"
            "3. 调 pytest 跑 + allure-pytest 产出 allure-results/\n"
            "4. 有 allure CLI 就再 `allure generate` 出 allure-report/HTML\n"
            "5. 写 environment.properties（plan 元信息）\n\n"
            "默认 report_dir：\n"
            "  <project-dir>/AI-自动化测试报告/<plan-id>/<时间戳-runid>/\n"
            "  ├── allure-results/    # 原始结果 JSON\n"
            "  ├── allure-report/     # HTML 报告（若有 allure CLI）\n"
            "  ├── environment.properties\n"
            "  └── test_<plan-id>.py  # 自动生成的 pytest 测试\n\n"
            "用 --alluredir 可自定义报告根目录。"
        ),
        parents=[shared],
    )
    test_p.add_argument(
        "--project", "--project-dir", dest="project_dir", required=True, metavar="DIR",
        help="项目工作目录（包含 AI-自动化测试计划/ 等子目录）",
    )
    test_p.add_argument(
        "--plan", "--plan-id", dest="plan_id", required=True, metavar="ID",
        help="测试计划 ID 或目录名（支持后缀模糊匹配）",
    )
    test_p.add_argument(
        "--headed", action="store_true",
        help="headed 模式：追加「用 --headed」到 Agent system_prompt",
    )
    test_p.add_argument(
        "--alluredir", default=None, metavar="DIR",
        help="自定义 allure 报告根目录（默认 <project-dir>/AI-自动化测试报告/<plan-id>/<时间戳-runid>/）",
    )

    # ---- smoke ----
    sub.add_parser(
        "smoke",
        help="冒烟测试：调一次 LLM 验证 .env + 模型连通性",
        parents=[shared],
    )

    return parser


# ===========================================================================
# 二、进度日志 + Agent 输出清洗
# ===========================================================================


def _make_progress(debug: bool = False) -> ProgressLogger:
    """统一的进度日志构造器（默认开启）。

    debug=True：
      - 打完整堆栈（异常时）
      - 打完整 tool 参数 / result 预览
      - 打子进程 payload 摘要 + 耗时 + stderr
      - ANSI 颜色在 TTY 上自动启用
    """
    return ProgressLogger(enabled=True, debug=debug)


def _emit_event_line(stamped_line: str) -> None:
    """Agent 事件流回调：每收到一条就打到 stderr + flush。"""
    print(stamped_line, file=sys.stderr, flush=True)


# 噪声行：包含这些关键词（句首或句中）的行直接丢掉
_NOISE_PATTERNS = [
    re.compile(r"^\s*让我[试试再看看说]"),                # "让我试试..." / "让我看看..."
    re.compile(r"^\s*看起来"),                          # "看起来 shell 解析..."
    re.compile(r"^\s*我将[按顺]"),                      # "我将按顺序..."
    re.compile(r"^\s*接下来[执行跑]"),                  # "接下来执行 Task 2..."
    re.compile(r"^\s*现在[执行试]"),                    # "现在执行 Task 3..."
    re.compile(r"^\s*Task\s*\d+\s*(是|是动态|完成了|失败了|已经|已给出|跳过)"),  # "Task 1 是动态函数..."
    re.compile(r"^\s*（.*）\s*$"),                       # 纯括号注释行
    re.compile(r"^\s*$"),                               # 空行
]

# 结构化行（保留）
_OK_TASK_RE = re.compile(r"^\[OK\]\s*task=")
_FAIL_TASK_RE = re.compile(r"^\[FAIL\]\s*task=")
_VAR_RE = re.compile(r"^VAR\s+\S+\s*=\s*\S+")
_DONE_RE = re.compile(r"^DONE\s+summary=")
_TABLE_SEP_RE = re.compile(r"^\s*\|.*\|\s*$")          # markdown 表格
_TABLE_HEADER_RE = re.compile(r"^\s*\|.*---.*\|\s*$")  # 表格分隔行


def _is_noise(line: str) -> bool:
    """判断一行是否是「自言自语」式噪声。"""
    for pat in _NOISE_PATTERNS:
        if pat.search(line):
            return True
    return False


def _is_structured(line: str) -> bool:
    """判断一行是否是结构化输出（保留）。"""
    return bool(
        _OK_TASK_RE.match(line)
        or _FAIL_TASK_RE.match(line)
        or _VAR_RE.match(line)
        or _DONE_RE.match(line)
    )


def _extract_titles_from_table_row(line: str) -> list[str]:
    """从汇总行里抽出 task title 列表（6.5+ 汇总样式用）。

    支持两种格式：
      1. markdown 表格行：| col1 | col2 | ... | ✓xxx ✗yyy(reason) ... | colN |
         - 找包含 ✓/✗ 的 cell，按空白切 token
         - ✓xxx → title = xxx
         - ✗xxx(reason) → title = xxx（去掉 (reason) 后缀）
      2. 线性格式（6.6）：`| ✓  Task X/Y  title |` 或 `| ✗  Task X/Y  title — reason |`
         - 一个 ✓/✗ 行只贡献 1 个 title
    """
    stripped = line.strip()

    # 格式 2：线性（6.6）— `✓/✗ Task X/Y  title  [— reason]`，
    # 可能被 `| ... |` 包成表格行（让 extract_key_lines 当表格行保留）
    # 优先匹配线性格式（格式 1 处理不了 standalone ✓ token）
    m = re.match(r"^\|?\s*[✓✗]\s+Task\s+\d+/\d+\s+(.+?)(?:\s+—\s+.*)?\s*\|?$", stripped)
    if m:
        return [m.group(1).strip()]

    # 格式 1：markdown 表格行（含 ✓xxx / ✗xxx token）
    if stripped.startswith("|"):
        parts = [p.strip() for p in stripped.strip("|").split("|")]
        titles: list[str] = []
        for cell in parts:
            if "✓" not in cell and "✗" not in cell:
                continue
            for token in cell.split():
                if token.startswith("✓") and len(token) > 1:
                    title = token[1:].strip()
                    if title:
                        titles.append(title)
                elif token.startswith("✗") and len(token) > 1:
                    title = token[1:].split("(", 1)[0].strip()
                    if title:
                        titles.append(title)
        return titles

    return []


def _count_task_status_lines(key_lines: list[str]) -> int:
    """数 [OK] + [FAIL] task= 行 + 表格 ✓/✗ 行数量（按 task 标题去重）。

    6.0：原版只数 [OK]/[FAIL] task= 行（避免 Agent 重复输出同一 task）。
    6.5：runner authoritative 输出走 markdown 表格（✓/✗），所以也要数表格行。
          同时统计两者，按 title 去重 → 给出真实的「实际跑过几个 task」数。
    """
    titles: set[str] = set()
    for line in key_lines:
        m = _OK_TASK_RE.match(line)
        if m:
            title = line.split("task=", 1)[1].strip()
            titles.add(title)
            continue
        m = _FAIL_TASK_RE.match(line)
        if m:
            title = line.split("task=", 1)[1].split("reason=", 1)[0].strip()
            titles.add(title)
            continue
        # 6.5：表格行（每行有 ✓xxx 或 ✗xxx token）
        titles.update(_extract_titles_from_table_row(line))
    return len(titles)


def _is_table_line(line: str) -> bool:
    """判断是否是 markdown 表格行（含「|---|---|」分隔行也保留）。"""
    return bool(_TABLE_SEP_RE.match(line)) or bool(_TABLE_HEADER_RE.match(line))


def extract_key_lines(full_text: str) -> list[str]:
    """从 Agent full_text 抽取「值得展示」的行：
      - 结构化行：[OK] / [FAIL] task=xxx / VAR name=value / DONE summary=xxx
      - markdown 表格（含分隔行）

    其他「让我尝试...」「看起来...」「接下来执行 Task X」这类噪声全部丢掉。

    返回清洗后的行列表；如果没抽到任何关键行，返回原文前 300 字（兜底）。
    """
    out: list[str] = []
    for line in full_text.split("\n"):
        if _is_noise(line):
            continue
        if _is_structured(line) or _is_table_line(line):
            out.append(line)

    if not out and full_text.strip():
        snippet = full_text.strip()[:300]
        out = [snippet + ("..." if len(full_text.strip()) > 300 else "")]

    return out


# ===========================================================================
# 三、子命令实现
# ===========================================================================


def cmd_run(args: argparse.Namespace, *, skills_dirs: Sequence[str]) -> int:
    """`aiqe-test-runner run --project-dir ... --plan-id ...` 实现。

    4.0 loop 模式：
      - progress 日志走 stderr（带时间戳 + 实时 flush），每个 task 单独切片
      - 最终结构化输出（[OK]/[FAIL]/DONE）走 stdout（runner._finalize_loop 已拼好）
      - fail-fast：第一个 FAIL task 立即返回，stdout 看到的就是「跑到那个 task 为止」的结果
    """
    project_dir = Path(args.project_dir).expanduser().resolve()
    if not project_dir.is_dir():
        raise ProjectDirNotFound(str(project_dir))

    debug = bool(getattr(args, "debug", False))
    progress = _make_progress(debug=debug)
    progress.banner(
        "aiqe-test-runner run（loop 模式）",
        subtitle=(
            "DEBUG 模式：完整堆栈 / 完整工具参数 / 子进程 payload + 耗时 / ANSI 颜色"
            if debug else None
        ),
    )
    progress.log(f"工作目录: {project_dir}")
    progress.log(f"测试计划: {args.plan_id}")
    if debug:
        progress.debug(f"Python: {sys.executable} ({sys.version.split()[0]})")
    if getattr(args, "system_prompt", None):
        progress.log(f"用户自定义 prompt: {len(args.system_prompt)} 字符", indent=1)
    if skills_dirs:
        for sd in skills_dirs:
            progress.log(f"加载 skill 目录: {sd}", indent=1)

    extra_prompt = getattr(args, "system_prompt", None) or ""

    summary, plan, expected_task_count = run_plan(
        plan_id=args.plan_id,
        project_dir=project_dir,
        extra_system_prompt=extra_prompt,
        skills_dirs=skills_dirs,
        progress=progress,
        on_agent_event=_emit_event_line,
    )

    # 阶段日志在 Agent 执行过程中已经实时打过（on_agent_event），
    # 这里只打 stdout 端的「清洗后最终结果」。
    # 注意：4.0 runner._finalize_loop 已经在 full_text 末尾拼好结构化 [OK]/[FAIL]/DONE 行，
    # extract_key_lines 会按 3.0 兼容的方式抽出来。
    key_lines = extract_key_lines(summary.full_text)
    if key_lines:
        print("\n".join(key_lines))
        actual_count = _count_task_status_lines(key_lines)
        # 4.0 fail-fast 下 actual_count < expected 通常意味着「跑到 N 就 FAIL 终止」
        # （不是 3.0 那种「Agent 偷懒只打 1 个 [OK]」的语义）
        if expected_task_count > 0 and actual_count < expected_task_count:
            print(
                f"[WARN] 实际只执行了 {actual_count}/{expected_task_count} 个 task "
                f"（4.0 loop 模式 fail-fast：第一个 FAIL 已终止 flow，详见 stdout 上面）。",
                file=sys.stderr,
            )
        elif actual_count == 0 and summary.full_text:
            print(
                f"[WARN] Agent 输出 {len(summary.full_text)} 字符但 0 个 [OK]/[FAIL] 行；"
                f"模型可能没按 prompt 格式输出。",
                file=sys.stderr,
            )
    elif summary.full_text:
        n_tools = len(summary.tool_calls)
        print(f"[OK] run: 计划执行完成（Agent 输出 {len(summary.full_text)} 字符，详见 stderr 阶段日志）")
        print(
            f"[WARN] Agent 输出中没有 [OK]/[FAIL] 结构化行，建议检查 prompt 约束。",
            file=sys.stderr,
        )
    else:
        n_tools = len(summary.tool_calls)
        progress.log(
            f"Agent 未返回文本（调了 {n_tools} 次工具；阶段日志已实时打在上方）",
            indent=1,
        )
        print(f"[OK] run: 计划执行完成（调 {n_tools} 次工具，详见 stderr 阶段日志）")
    return 0


def cmd_chat(args: argparse.Namespace, *, skills_dirs: Sequence[str]) -> int:
    """直接对话（Phase 2 兼容），也加实时日志。"""
    progress = _make_progress(debug=bool(getattr(args, "debug", False)))
    progress.banner("aiqe-test-runner chat")
    progress.log(f"prompt: {args.prompt}")

    extra_prompt = getattr(args, "system_prompt", None) or None
    summary = agent_stream(
        args.prompt,
        system_prompt=extra_prompt,
        skills_dirs=skills_dirs,
        on_event=_emit_event_line,
    )

    if summary.full_text:
        print(f"[OK] chat: {summary.full_text}")
    else:
        print("[OK] chat: (模型未返回文本)")
    return 0


def cmd_smoke(args: argparse.Namespace, *, skills_dirs: Sequence[str]) -> int:
    """冒烟测试：调一次 LLM 验证 .env + 模型连通性。"""
    progress = _make_progress(debug=bool(getattr(args, "debug", False)))
    progress.banner("aiqe-test-runner smoke")

    summary = agent_stream(
        "你好，你是谁？请用一句话用中文回答。",
        skills_dirs=skills_dirs,
    )
    progress.log(f"模型回复 {len(summary.full_text)} 字符 / 调用 {len(summary.tool_calls)} 次工具")
    print(f"[OK] smoke: model replied ({len(summary.full_text)} chars, {len(summary.tool_calls)} tool calls)")
    if summary.full_text:
        print(summary.full_text)
    return 0


def cmd_test(args: argparse.Namespace, *, skills_dirs: Sequence[str]) -> int:
    """`aiqe-test-runner test --project ... --plan ...` 实现。

    5.0 新增：pytest + allure 集成。
    """
    from .pytest_integration import run_test

    project_dir = Path(args.project_dir).expanduser().resolve()
    if not project_dir.is_dir():
        raise ProjectDirNotFound(str(project_dir))

    debug = bool(getattr(args, "debug", False))
    progress = _make_progress(debug=debug)
    progress.banner(
        "aiqe-test-runner test（pytest + allure 集成）",
        subtitle=(
            "DEBUG 模式：完整堆栈 / 完整工具参数 / 子进程 payload + 耗时 / ANSI 颜色"
            if debug else None
        ),
    )
    progress.log(f"工作目录: {project_dir}")
    progress.log(f"测试计划: {args.plan_id}")
    progress.log(f"headed 模式: {bool(getattr(args, 'headed', False))}")
    if getattr(args, "alluredir", None):
        progress.log(f"自定义报告目录: {args.alluredir}")
    if skills_dirs:
        for sd in skills_dirs:
            progress.log(f"加载 skill 目录: {sd}", indent=1)

    # 找 aiqe_test_runner 的 src 路径（写到测试文件 sys.path 保底用）
    aiqe_src = Path(__file__).resolve().parent.parent  # aiqe_test_runner/src

    extra_prompt = getattr(args, "system_prompt", None) or ""
    headed = bool(getattr(args, "headed", False))
    alluredir = (
        Path(args.alluredir).expanduser().resolve()
        if getattr(args, "alluredir", None)
        else None
    )

    # 重要：把 skills_dirs 解析成绝对路径 —— 因为生成的测试文件会在
    # cwd=project_dir 的子进程里跑，相对路径会找不到
    abs_skills_dirs = [str(Path(sd).expanduser().resolve()) for sd in skills_dirs]

    def _emit(line: str) -> None:
        """实时打印 pytest 子进程输出。Windows 上 sys.stderr 可能是 GBK，
        pytest 输出含中文会炸；用 errors='replace' + sys.stderr.reconfigure 双保险。"""
        try:
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass
        print(line, file=sys.stderr, flush=True)

    try:
        result = run_test(
            plan_id=args.plan_id,
            project_dir=project_dir,
            skills_dirs=abs_skills_dirs,
            extra_system_prompt=extra_prompt,
            headed=headed,
            alluredir=alluredir,
            aiqe_runner_src=aiqe_src,
            version=__version__,
            debug=debug,
            on_event=_emit,
        )
    except FileNotFoundError as e:
        raise ProjectDirNotFound(str(e).replace("项目目录不存在：", ""))

    # 总结
    progress.log("")
    progress.log(f"测试报告目录: {result.report_dir}")
    progress.log(f"  ├── allure-results: {result.alluredir}")
    progress.log(f"  ├── 测试文件:      {result.test_file}")
    if result.allure_html_ok:
        progress.log(f"  └── allure-report:  {result.html_report_dir} (HTML)")
    else:
        progress.log(f"  └── allure-report:  跳过（{result.allure_html_msg}）")
    progress.log(f"pytest exit code: {result.pytest_exit_code}")

    # stdout 输出关键信息（便于脚本 capture）
    print(f"[OK] test: 报告 {result.report_dir}")
    if result.allure_html_ok:
        print(f"[OK] test: HTML 报告 {result.html_report_dir}")
    else:
        print(f"[WARN] test: HTML 报告跳过：{result.allure_html_msg}", file=sys.stderr)

    # pytest exit code 透传（0=全过，1=有失败）
    return result.pytest_exit_code if result.pytest_exit_code in (0, 1, 2, 5) else 1


# ===========================================================================
# 四、命令路由（必须在 cmd_* 之后定义，否则 _HANDLERS 找不到 name）
# ===========================================================================


_HANDLERS = {
    "run": cmd_run,
    "test": cmd_test,
    "chat": cmd_chat,
    "smoke": cmd_smoke,
}


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0

    skills_dirs = getattr(args, "skills_dir", None) or []
    handler = _HANDLERS[args.command]
    try:
        return handler(args, skills_dirs=skills_dirs)
    except CliError as e:
        print(f"[FAIL] {args.command}: {e.message}")
        return 1
    except KeyboardInterrupt:
        return 130
    except Exception as e:
        if getattr(args, "debug", False):
            raise
        print(f"[FAIL] {args.command}: {e}")
        print(f"[FAIL] 提示：用 --debug 重试可看到完整堆栈。")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())