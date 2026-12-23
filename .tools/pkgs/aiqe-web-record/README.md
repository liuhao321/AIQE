# aiqe-web-record

交互式网页录制命令行工具：基于 Playwright 打开 headed Chromium，在页面上注入一个悬浮 **SNAP 控制面板**，
并在会话内开一个**本地控制通道**（只监听 127.0.0.1）。

面板 = 录制控制台，三个作用：

- **SNAP**：用户点一次采一次（截图 + a11y DOM 快照）；
- **授权 AI 采集**：用户点一下，外部命令才允许采集（AI 直接调 Bash 也绕不过）；
- **结束录制**：点一下关浏览器、结束录制进程、回收会话。

## 安装

```bash
pip install -e ./.tools\pkgs\aiqe-web-record
python -m playwright install chromium
```

要求：Python 3.11+，playwright 1.57.x（chromium-1200 内核）。

## 用法

```bash
# 启动录制会话（后台常驻；会话全局只能有一个）
aiqe-web-record record https://example.com -o <工作空间根目录>

# 查看会话状态（--wait 会轮询等待，避免启动几秒内的假阴性）
aiqe-web-record status --wait 20

# 外部触发一次采集（AI 自动采集；需要用户先在面板点授权）
aiqe-web-record snapshot --module "车队管理" --func "添加车辆" --desc "添加车辆弹窗"

# 授权状态（一般用面板上的按钮；--grant/--revoke 供排错）
aiqe-web-record auth --status

# 结束会话（关浏览器）
aiqe-web-record stop
```

## 控制通道

会话启动后会在 127.0.0.1 上随机端口开一个 HTTP 控制服务，`status` 里能拿到 `controlUrl`：

| 方法 | 路径 | 作用 |
|------|------|------|
| POST | /shot | 触发一次采集，body `{"module","func","desc"}`（**需授权**） |
| POST | /stop | 结束会话 |
| GET | /status | 返回批次号与已采集数 |

## 授权机制

平台的 Bash 工具在 DONT_ASK 模式下整条放行，AI 可以直接跑采集命令，用户没有拦截点。
平台侧不能弹确认框（会挂死会话），所以闸门落在 CLI 层：

- 授权只能由**用户在 SNAP 面板上点「授权 AI 采集」**授予；
- 授权文件：`%LOCALAPPDATA%\aiqe-web-record\authorization.json`，默认有效期 60 分钟；
- 授权同时管住 `aiqe-web-record snapshot` 与 `aiqe-web-cli start`；
- 未授权时命令返回 `{"ok":false,"reason":"not authorized"}`，退出码 3，且不启动任何浏览器。

## 为什么要外部触发

被测系统常用原生 `<dialog>` / `inert` / 焦点陷阱，此时整个文档失去交互能力：
页面上的 SNAP 面板点不动（甚至点 SNAP 时弹窗会被「点空白关弹窗」的 document 级监听器关掉）。
`snapshot` 命令绕开页面，直接驱动录制器截图 + 抓 DOM，弹窗照样能拍到。

## 互斥

`record` 在启动前会检查是否已有活着的会话：有就直接拒绝，退出码 **2**，
返回 `{"ok":false,"reason":"session already running",...}`，不会再弹第二个浏览器窗口。

## 输出文件

```
<ROOT>/AI-信息采集/<模块>/<功能点>/
├── img/screenshot_NNN.png
└── json/dom_NNN.json
```

目录按**语义**组织，不套时间戳批次层。序号在每个功能点目录内独立续排（再采一次是 002，不覆盖旧图）。
`dom_NNN.json`：`{"content": <a11y 快照>, "img": "img/screenshot_NNN.png", "module", "func", "desc", "batchId", "collectedAt", "url"}`。

## 作为模块运行

```bash
python -m aiqe_web_record record https://example.com
```

## 测试

```bash
python -m pytest -q
```
