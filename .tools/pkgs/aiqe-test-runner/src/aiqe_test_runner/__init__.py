"""aiqe-test-runner: 命令行驱动的 AI 测试执行器（AgentScope）。

Phase 6.5（loop 模式 + flow 强约束 + jinja2 渲染 + regex 抽取 + allure 子步骤 + 多 flow 隔离 + Bash cwd 一致 + **极简汇总表格**）：
- 按 plan → flow → task 自动跑 AIQE 测试计划
- **多 flow 串行：每个 flow 独立构造 Agent + 隔离 context（不累积动态函数输出）**
- **Bash 工具 cwd = project_dir.parent**：让 Write 工具写的相对路径文件能被 Bash 工具找到
- **6.5 极简汇总表格**：每 flow 一行 + Plan 汇总行；agent 重复 task= 行单独放 debug 表
- 每个 task = input / detail / output 三段式
- 代码侧 jinja2 渲染 input/detail，regex 从 agent stdout 抽取 output 变量
- allure 报告里每个 task 显示 3 个子步骤（input/detail/output）+ 附件
- 同 5.0：pytest + allure 集成（test 子命令，每个 flow 一个 pytest case）

Phase 6.1.2（allure 标题改造）：
- case 标题用 meta.yaml 的 sourceFlowName（中文业务名），无则 fallback 到 name/source_flow_id
- 重复 sourceFlowName 自动加 (1)/(2)/(3) 后缀（按 plan.flows 出现顺序，独立计数）

修复历史：
- 6.0 → 6.1：加 flow_executor（jinja2 渲染 + regex 抽取）+ per-task 上下文（allure 子步骤）
- 6.1 → 6.1.2：allure 标题用 sourceFlowName + 自动去重
- 6.1.2 → 6.3：**多 flow 串行执行 + 每个 flow 独立 Agent/context + 跨 flow DONE 汇总**
  - 旧版（≤6.1.2）bug：plan 含 N 个 flow 时只跑 plan.flows[0]，其余 flow 被静默丢弃
  - 6.3 按 plan.flows 顺序跑全部 flow；pytest 模式仍按 flow_ref 指定单 flow 跑（向后兼容）
- 6.3 → 6.4：**Bash 工具 cwd = project_dir.parent**
  - 旧版（≤6.3）bug：runner 的 cwd = host os.getcwd()，但 agent 经常用相对路径写 req.json，
    Bash 工具在不同环境下找不到文件 → agent 反复重试同一命令陷入死循环
  - 6.4 把 Bash 工具的 cwd 显式设到 project_dir.parent，让 Write/Bash 相对路径一致
- 6.4 → 6.5：**汇总报告改极简表格 + agent debug 表**
  - 旧版汇总输出：每 task 一行 [OK]/[FAIL]，agent 重复 task= 行混在一起很难读
  - 6.5 改成 markdown 表格：每 flow 一行 + Plan 汇总行；agent 重复行单独 debug 表
  - cli.py WARN 计数：原版只数 [OK]/[FAIL] task= 行（agent noise 会污染计数）
  - 6.5 让 _count_task_status_lines 也数表格行 ✓/✗ entries → WARN 数字真实
"""

from __future__ import annotations

# 必须先 import：httpx2 的 brotli 解码器在某些版本会传 kwargs 给
# brotli.Decompressor.process()，触发 ``TypeError: process() takes no
# keyword arguments``。compat 模块 import 时自动 monkey-patch。
from . import compat  # noqa: F401

__version__ = "0.6.6"

__all__ = ["__version__", "compat"]
