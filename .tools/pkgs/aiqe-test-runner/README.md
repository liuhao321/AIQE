# aiqe-test-runner 6.0

命令行驱动的 AI 测试执行器（[AgentScope](https://github.com/modelscope/agentscope)）。

- **Phase 1（1.0）**：构造 Agent + 调一次 LLM
- **Phase 2（2.0）**：6 件套工具 + 本地 skill 目录
- **Phase 3（3.0）**：按 plan → flow → task 自动跑 AIQE 测试计划
- **Phase 4（4.0）**：按 task 循环跑 flow，失败快速终止
- **Phase 5（5.0）**：pytest + allure 集成
- **Phase 6（6.0，当前）**：**flow 强约束**——每个 task = input / detail / output 三段式，代码侧 jinja2 渲染 + regex 抽取

## 6.0 vs 5.0 关键变化

5.0 把 task 拼成大 UserMsg 让 Agent 自由发挥，Agent 要自己管理 `{{变量}}` 占位符 + 输出 `VAR xxx=yyy` 行。

6.0 把 task 拆成三段式：

```yaml
- title: 正常登录
  type: web

  # 1. input（jinja2 模板，代码用 flow.context 渲染）
  input:
    手机号: "{{手机号}}"
    密码:   "{{密码}}"

  # 2. detail（jinja2 模板，渲染后交给 agent；Agent 看到的就是已渲染文本）
  detail: |
    用 aiqe-web-cli 打开 {{ input.URL }}
    在「手机号」输入框输入 {{ input.手机号 }}
    在「密码」输入框输入 {{ input.密码 }}
    点击「登录」按钮
    完成后输出：Token: <your_token>

  # 3. output（regex 规则，代码从 agent stdout 抽取变量写回 flow.context）
  output:
    - name: 登录Token
      pattern: 'Token[=:]\s*(\S+)'   # re.search，第 1 个捕获组
      group: 1
```

**Agent 的工作被简化：**
- 不需要管 `{{变量}}` 替换（代码已渲染）
- 不需要管 `VAR xxx=yyy` 输出（代码用 regex 自动抽取）
- 只需要按 detail 描述执行，在工具输出里让变量名可被 regex 抓到

### 6.0 vs 5.0 对比

| 维度 | 5.0 | 6.0 |
|------|-----|-----|
| 变量渲染 | Agent 自己替换 `{{xxx}}` | **代码侧 jinja2** 渲染 detail |
| detail 来源 | case yaml steps（Agent 读文件） | **task.detail**（jinja2 模板，渲染后直接交给 agent） |
| 输出变量 | Agent 输出 `VAR xxx=yyy` | **task.output 的 regex** |
| 缺失变量 | 保留 `{{xxx}}` 让 Agent 处理 | **jinja2 StrictUndefined 抛错** → fail-fast |
| Agent 自由度 | 自由发挥 | 紧约束（detail 是渲染好的精确指令） |
| 5.0 兼容 | — | ✅ task.input/output 为空时 fallback 到 input_datas / VAR 行 |

## 安装

```bash
.venv/Scripts/python.exe -m pip install -e aiqe-test-runner/04-apps/aiqe-test-runner
.venv/Scripts/python.exe -m pip install 'agentscope==2.0.8' PyYAML pydantic pytest allure-pytest jinja2
```

## 配置

当前 CWD 下 `.env`：

```bash
OPENAI_API_KEY=sk-xxx
OPENAI_BASE_URL=http://your-llm-gateway/v1
OPENAI_MODEL_NAME=your-model-name
```

## 用法

### 跑测试 + 生成 allure 报告（6.0 主用例）

```bash
aiqe-test-runner test \
  --project ./examples/project_data \
  --plan plan-20260610182912 \
  --skills-dir ./examples/skills \
  --system-prompt "demo" \
  --headed
```

### 沿用 5.0 loop 模式（控制台 [OK]/[FAIL]）

```bash
aiqe-test-runner run \
  --project-dir ./examples/project_data \
  --plan-id plan-20260610182912
```

## flow.context 生命周期

```
context = {}                              # 初始空
   ↓
build_execution_context():
   ├─ context.update(env_vars)            # AI-环境变量/<env>/env_var.yaml
   └─ for task in dynamic-functions:
         execute() → context.update(...)  # 动态函数返回值
   ↓
for task in flow.tasks (api/web/app):
   ├─ input = jinja2_render(task.input, context)
   ├─ detail = jinja2_render(task.detail, {"input": input, **context})
   ├─ agent 执行
   ├─ output_vars = regex_extract(task.output, agent_output)
   └─ context.update(output_vars)         # 后续 task 可见
```

## Project layout

按 6 角色 + pytest 集成 + flow_executor：

```
aiqe-test-runner/04-apps/aiqe-test-runner/
├── pyproject.toml
├── README.md
├── .gitignore
└── src/
    └── aiqe_test_runner/
        ├── __init__.py              # 版本号 0.6.2
        ├── cli.py                   # 入口：cmd_run / cmd_test / cmd_chat / cmd_smoke
        ├── agent.py                 # 智能体：build_agent + 事件摘要
        ├── runner.py                # 智能体执行：run_plan_loop_stream + ProgressLogger
        ├── flow_executor.py         # 🆕 6.0：jinja2 渲染 + regex 抽取
        ├── plan_loader.py           # 数据加载：plan / flow / case（含 task.input/detail/output）
        ├── schema.py                # 数据契约：Plan / Flow / Task / Case + TaskOutputSpec
        ├── tools.py                 # tool：6 件内置 + DynamicFunctionTool
        ├── dynamic_function.py      # 动态方法执行：子进程入口 + DynamicFunctionTool
        ├── skills.py                # skill 加载
        ├── errors.py                # CliError + 子类
        ├── compat.py                # httpx2 brotli decoder monkey-patch
        └── pytest_integration.py    # pytest + allure 集成（5.0 沿用）
```

## 5.0 → 6.0 升级路径

如果你已有 5.0 格式的 task YAML：

**方式 A（推荐）：保持 5.0 格式，6.0 自动 fallback**
- task.input/output 没填 → 用 task.input_datas/output_datas
- task.detail 没填 → 用 case.yaml 的 case_content.steps
- Agent 仍可输出 `VAR xxx=yyy` → 6.0 fallback 扫这些行

**方式 B：升级到 6.0 三段式**
- 把 task.input_datas 改成 task.input（值变 jinja2 模板）
- 把 case_content.steps 提到 task.detail
- 把 VAR 输出改成 task.output（regex spec）

## 常见问题

| 报错 | 原因 | 修复 |
|------|------|------|
| `jinja2 渲染失败：'xxx' is undefined` | 6.0 StrictUndefined：变量不在 context | 1) 检查 env_var.yaml；2) 确认上游 task.output 正确抽取 |
| `output 抽取：0 个变量` | regex 没匹配到 agent stdout | 调整 pattern 让 agent 工具输出可被匹配 |
| `ModuleNotFoundError: No module named 'jinja2'` | jinja2 没装 | `pip install jinja2` |
| `pytest 9.x + 残留 dist-info` | 系统 Python 残留旧 dist-info | 6.0 默认带 `-p no:aiqe_test_runner` 兜底；根治删 `~uace_ai_test_runner-*.dist-info/` |

## 关联

- 主调度（loop + flow 强约束） → [runner.py](src/aiqe_test_runner/runner.py)
- 🆕 jinja2 渲染 + regex 抽取 → [flow_executor.py](src/aiqe_test_runner/flow_executor.py)
- pytest + allure 集成 → [pytest_integration.py](src/aiqe_test_runner/pytest_integration.py)
- 数据加载 → [plan_loader.py](src/aiqe_test_runner/plan_loader.py)
- dataclass 定义 → [schema.py](src/aiqe_test_runner/schema.py)
- CLI 入口 → [cli.py](src/aiqe_test_runner/cli.py)
