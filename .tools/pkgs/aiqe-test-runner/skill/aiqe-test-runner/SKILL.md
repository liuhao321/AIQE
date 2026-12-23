---
name: aiqe-test-runner
description: 通过 aiqe-test-runner CLI 按 plan → flow → task 自动跑 AIQE 测试计划。Phase 6：flow 强约束（每个 task = input/detail/output 三段式，代码侧 jinja2 渲染 + regex 抽取），pytest + allure 集成。
---

# aiqe-test-runner

## 触发词
- "用 aiqe-test-runner 跑一下这个测试计划"
- "执行 plan xxx"
- "跑 plan-web-20260921-xxx"
- "按测试计划跑回归"
- "生成 allure 报告"
- "跑 pytest + allure"
- "6.0 / v6 / 三段式 task"

## 前置
1. 项目装好：`pip install -e aiqe-test-runner/04-apps/aiqe-test-runner`
   + `pip install 'agentscope==2.0.8'` + `pip install PyYAML` + `pip install pydantic`
   + `pip install pytest allure-pytest jinja2`
   + （可选）`allure` CLI：用于生成 HTML 报告
2. 当前 CWD 下有 `.env`：
   - `OPENAI_API_KEY` / `OPENAI_BASE_URL` / `OPENAI_MODEL_NAME`

## 核心命令

```
# pytest + allure 集成
aiqe-test-runner test \
  --project <DIR> --plan <ID> \
  [--skills-dir <PATH>] [--system-prompt <TEXT>] \
  [--headed] [--alluredir <DIR>]

# 4.0 沿用：loop 模式（控制台 [OK]/[FAIL]）
aiqe-test-runner run --project-dir <DIR> --plan-id <ID>

# 调试
aiqe-test-runner --debug test --project ... --plan ...
```

## 6.0 三段式 task（input / detail / output）

```yaml
- title: 正常登录
  type: web

  # 1. input（jinja2 模板，用 flow.context 渲染）
  input:
    手机号: "{{手机号}}"
    密码:   "{{密码}}"

  # 2. detail（jinja2 模板，渲染后交给 agent）
  detail: |
    用 aiqe-web-cli 打开 {{ input.URL }}
    在「手机号」输入框输入 {{ input.手机号 }}
    在「密码」输入框输入 {{ input.密码 }}
    点击「登录」按钮
    完成后输出：Token: <your_token>

  # 3. output（regex 规则，从 agent stdout 抽取）
  output:
    - name: 登录Token
      pattern: 'Token[=:]\s*(\S+)'   # re.search，第 1 个捕获组
      group: 1
```

**关键点：**
- 代码侧 jinja2 渲染（**StrictUndefined**：缺失变量立刻抛错）
- 同一个 Agent 贯穿整个 flow，对话历史累积
- flow.context 累积：env vars + dynamic-function 输出 + 后续 task 的 output 抽取
- 失败快速终止（fail-fast）

## 5.0 兼容

| 6.0 字段 | 5.0 fallback（字段为空时使用） |
|----------|-------------------------------|
| `task.input` | `task.input_datas`（值是 `{{xxx}}` 模板字符串） |
| `task.detail` | case yaml 的 `case_content.steps` |
| `task.output` | 扫 agent stdout 里的 `VAR xxx=yyy` 行（5.0 方式） |

老 YAML 不需要改，直接跑 6.0 即可。

## flow.context 生命周期

```
context = {} (空)
   ↓
build_execution_context() 时：
   ├─ context.update(env_vars)            # AI-环境变量/<env>/env_var.yaml
   └─ for dynamic-function task:
         execute() → context.update(...)  # 动态函数返回值

每个非 dynamic-function task 执行后：
   ├─ input = jinja2_render(task.input, context)
   ├─ detail = jinja2_render(task.detail, {"input": input, **context})
   ├─ agent.execute(detail) → agent_output
   ├─ output_vars = regex_extract(task.output, agent_output)
   └─ context.update(output_vars)         # 后续 task 可见
```

## 项目目录约定（v2 规范）

```
{project-dir}/
├── AI-自动化测试计划/{plan-id}/meta.yaml
├── AI-自动化测试编排/{flow-id}.yaml   ← task 写在这里（用 v6 三段式）
├── AI-自动化测试用例/{type}/{group}/{title}.yaml
├── AI-动态函数管理/{group}/{func}.py
└── AI-环境变量/{env-name}/env_var.yaml
```

参考真实项目：`D:\Code\AIQECourse\Phase2\示例项目-读书屋`

## 常见问题

| 报错 | 原因 | 修复 |
|------|------|------|
| `jinja2 渲染失败：'xxx' is undefined` | 6.0 StrictUndefined：变量不在 context | 1) 检查 env_var.yaml；2) 确认上游 task.output 正确抽取 |
| `output 抽取：0 个变量` | regex 没匹配 agent stdout | 调整 pattern 让 agent 工具输出可被匹配 |
| `ModuleNotFoundError: No module named 'jinja2'` | jinja2 没装 | `pip install jinja2` |
| `ModuleNotFoundError: No module named 'pytest'` | pytest 没装 | `pip install pytest allure-pytest` |
| `pytest 9.x + 残留 dist-info` | 系统 Python 残留旧 dist-info | 6.0 默认带 `-p no:aiqe_test_runner` 兜底 |
| `找不到测试计划目录：<path>` | --project 路径错 | 检查路径 |
| `allure CLI 未在 PATH 中` | allure 没装（可忽略） | 装 allure：https://docs.qameta.io/allure/ |

## 关联

- 主调度（loop + flow 强约束） → [runner.py](../../src/aiqe_test_runner/runner.py)
- 🆕 6.0 jinja2 渲染 + regex 抽取 → [flow_executor.py](../../src/aiqe_test_runner/flow_executor.py)
- pytest + allure 集成 → [pytest_integration.py](../../src/aiqe_test_runner/pytest_integration.py)
- 数据加载 → [plan_loader.py](../../src/aiqe_test_runner/plan_loader.py)
- dataclass 定义 → [schema.py](../../src/aiqe_test_runner/schema.py)
- CLI 入口 → [cli.py](../../src/aiqe_test_runner/cli.py)
- 同类命令行工具 → [aiqe-web-cli](../../../../apps/aiqe-web-cli)、[aiqe-android-cli](../../../../apps/aiqe-android-cli)
