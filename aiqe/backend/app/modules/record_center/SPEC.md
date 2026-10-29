# record_center 模块规范（抓包录制）

> 目标：让智能体在会话里能**真正启动 / 停止**一次 HTTP/HTTPS 抓包录制，
> 并把控制面板地址、录制文件落盘位置告诉用户。
> 依赖方向：`chat → record_center`（单向，无环）。

## 1. 为什么需要这个模块

`huace-mitmproxy-record` 这个技能（`huace-mitmproxy-record`）的核心动作是跑一条命令：

```bash
huace-mitmproxy-record record
```

但这条命令**不能用 AgentScope 的 Bash 工具跑**：

| 问题 | 说明 |
|------|------|
| **它是常驻前台进程** | 起 mitmweb → 等 Web UI → 起 9090 控制面板 → 等用户点「🛑 停止录制」，全程阻塞 |
| Bash 工具会超时 | AgentScope 的 Bash 最长 600 秒，超时**杀进程** → 录制中断、raw 文件可能丢 |
| Bash 默认关闭 | `AI_ENABLE_BASH_TOOL=false`；为它开 Bash 等于给模型一条任意命令通道 |

所以平台自己接管这个子进程，并把「启动 / 停止 / 查看状态 / 看摘要」做成
**固定 ALLOW 权限的智能体工具** —— 模型调用它不会触发任何人工确认。

## 2. 命令行契约

```
huace-mitmproxy-record record
    [--output <根目录>]        默认 ./AI-信息采集（相对子进程 CWD，所以要传绝对路径）
    [--batch-id <批次号>]      默认 YYYYMMDD-HHMMSS（自己算 → 批次目录可预测）
    [--port 8080]              mitmproxy 代理端口（客户端指向这里）
    [--web-port 8081]          mitmweb Web UI 端口
    [--control-port 9090]      控制面板端口（带「🛑 停止录制」按钮）
    [--resource-filter off|static|api-only]
    [--no-browser]             不打开引导浏览器
```

| 子命令 | 用途 |
|--------|------|
| `record` | 启动录制（常驻，本模块唯一启动的子命令） |
| `stop` | 停后台录制（**强杀**，见 §4 的降级说明） |
| `check` | 环境自检（mitmproxy / CA 证书） |

**可执行文件定位**：优先 `shutil.which("huace-mitmproxy-record")`；
找不到就退回 `[sys.executable, "-m", "huace_mitmproxy_record"]`。

> ⚠️ `huace_mitmproxy_record/__main__.py` 调 `main()` 时**没有 `sys.exit()`**，
> 所以 `python -m` 的退出码恒为 0 —— **不要拿退出码判断成功与否**，
> 要看「控制面板端口能不能连上」和「批次目录里有没有 raw*.json」。

## 3. 子进程生命周期

### 3.1 启动（`recorder.spawn_record`）

| 环节 | 做法 |
|------|------|
| 批次号 | **平台自己算**：`%Y%m%d-%H%M%S`，同秒重复就加 `-2` / `-3` 后缀 |
| 输出根 | `<项目工作空间>/AI-信息采集`（**绝对路径**，CLI 会按子进程 CWD 解析） |
| 批次目录 | `<输出根>/<批次号>` —— 与 CLI 内部算的路径一致（`cli.py`：`batch_dir = Path(args.output).resolve() / batch_id`） |
| 脱离父进程 | Windows：`CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW`；POSIX：`start_new_session=True` |
| 输出重定向 | stdout/stderr → `<批次目录>/recorder.log`（**写文件不写管道**：不会管道缓冲死锁，也不用人抽） |
| stdin | `DEVNULL` —— 子进程不去抢服务端的控制台输入 |
| 就绪判定 | 轮询 `control_port` 的 TCP 连接（最长 `AI_RECORD_STARTUP_TIMEOUT` 秒）；同时盯 `proc.poll()`，CLI 提前退出就报错并把 `recorder.log` 的尾部贴出来 |

### 3.2 停止（`recorder.stop_record`）—— 先优雅，再强杀

| 顺序 | 手段 | 说明 |
|------|------|------|
| 1 | `POST http://127.0.0.1:<control_port>/__recorder_stop__` | **优雅**：CLI 的 stop_event → SIGTERM mitmweb → mitmweb 的 `done()` 钩子把 raw 刷盘 |
| 2 | 等 CLI 自己退出 | 最多 `AI_RECORD_STOP_TIMEOUT` 秒 |
| 3 | `huace-mitmproxy-record stop` | **强杀**（Windows `taskkill /T /F`）—— 会跳过 mitmweb 的 `done()` 钩子，raw 可能丢 |
| 4 | `proc.terminate()` | 最后兜底 |

**为什么不让模型直接用 `stop` 子命令**：它写的是 **mitmweb 的 pid**，
`taskkill /F` 掉 mitmweb 就跳过了刷盘钩子 —— 这正是技能文档里「录完 raw 文件为空」
的第 5 号已知问题。控制面板的停止按钮走的是优雅路径。

### 3.3 同时只能有一个录制

CLI 把 **mitmweb 的 pid** 写进**全局**的 `~/.huace-mitmproxy-record.pid`，
两个录制同时跑会互相覆盖这个文件。本模块用模块级锁 + 进程内单例记录挡住第二次启动，
返回「已有录制在进行，请先停止」。

## 4. 智能体工具（`tools.py`）

四个工具，权限**写死 ALLOW**（`PermissionDecision(behavior=PermissionBehavior.ALLOW)`）
—— 引擎看到 ALLOW 直接放行，**永远不会触发人工确认**。

| 工具名 | 作用 | 返回 |
|--------|------|------|
| `StartHttpRecording` | 启动录制 | 控制面板地址、代理地址、批次目录、输出根 |
| `StopHttpRecording` | 停止录制 | 批次目录、已生成的 raw 文件 |
| `HttpRecordingStatus` | 看状态 | 是否在录、控制面板地址、批次目录、已录条数 |
| `InspectHttpRecording` | 看录制摘要 | 调用技能自带的 `scripts/inspect_recording.py` 拿摘要 |

**输出目录必须由平台校验**：`FunctionTool` 不走 `ProjectBackend`，
所以工具自己要判断 `output_dir` 是否落在项目工作空间内，越界直接拒绝。

**为什么要有 `InspectHttpRecording`**：技能文档明确要求
「禁止用 Read 直接打开 raw{NN}.json」（一次录制几百 KB ~ 几 MB，会把上下文撑爆）。
给模型一个「只看摘要」的工具，比在提示词里写禁止更管用。

## 5. HTTP 接口（`router.py`，前缀 `/record-center`）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/record-center/status` | 当前录制状态 |
| POST | `/record-center/start` | 启动录制（body 可选 `resourceFilter` / `openBrowser`） |
| POST | `/record-center/stop` | 停止录制 |

全部要登录（`get_current_user`），与其它模块一致。
统一响应格式 `{ok, message, data}`。

## 6. 配置项（`backend/.env`）

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `AI_RECORD_ENABLED` | `false` | **总开关**。关掉就不给智能体挂录制工具，接口也拒绝启动 |
| `AI_RECORD_PROXY_PORT` | `8080` | mitmproxy 代理端口 |
| `AI_RECORD_WEB_PORT` | `8081` | mitmweb Web UI 端口 |
| `AI_RECORD_CONTROL_PORT` | `9090` | 控制面板端口 |
| `AI_RECORD_OUTPUT_DIRNAME` | `AI-信息采集` | 输出根目录名（相对于项目工作空间） |
| `AI_RECORD_STARTUP_TIMEOUT` | `60.0` | 启动等待控制面板就绪的最长秒数 |
| `AI_RECORD_STOP_TIMEOUT` | `30.0` | 停止等待 CLI 退出的最长秒数 |

> 默认关：录制会**拉起真实进程**，首次运行还可能**装系统 CA 证书**（要管理员权限）。
> 要用再显式打开。

## 7. 文件结构

```
app/modules/record_center/
├── SPEC.md       # 本文件
├── __init__.py
├── recorder.py   # CLI 子进程封装：起 / 停 / 探端口（无 DB、无 FastAPI）
├── service.py    # 业务逻辑：单例守卫、批次目录、状态快照
├── tools.py      # 给 AgentScope 的 FunctionTool（固定 ALLOW 权限）
├── schemas.py    # Pydantic 入参/出参
└── router.py     # GET/POST /record-center/*
```

`recorder.py` 只依赖 stdlib（不碰 DB / FastAPI），所以测试里可以单独打桩。

## 8. 测试

`tests/test_record_center.py`（**不真的拉起 mitmproxy**，把 `subprocess.Popen` 打桩）：

- 批次号格式 / 同秒去重
- 批次目录落在工作空间内
- 启动时传给 CLI 的参数（`record` / `--output` 绝对路径 / `--batch-id` / `--no-browser` / `--control-port`）
- 子进程是脱离的（`creationflags` / `start_new_session`）、stdout 指向文件、stdin 是 DEVNULL
- CLI 提前退出 → 报错并带日志尾部
- 停止走控制面板 `POST /__recorder_stop__`；失败时降级到 CLI `stop`
- 三个工具的权限都是 ALLOW
- 输出目录越界被拒
- 工具已挂进 Toolkit
- 第二个录制被拒
- HTTP 路由 start / stop / status
