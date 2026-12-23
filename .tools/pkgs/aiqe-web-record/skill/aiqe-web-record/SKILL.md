---
name: aiqe-web-record
description: 采集网页 UI 并落盘成按模块/功能点组织的目录（截图 + DOM/a11y 快照），供后续 AI 分析、归档或交给他人。当用户说「采集页面信息」「采集一下这个页面」「抓一下页面」「录一下后台」「截一下这个页面」「把页面信息存下来」，或需要把页面的截图+DOM 存进 AI-信息采集/ 目录时使用。流程：环境校验 → 确认 URL → 后台启动录制 → status 确认 → 用户在面板点「授权 AI 采集」（AI 自动采集的前提）→ 采集（面板 SNAP 或外部 snapshot 命令）→ 结束时 stop 或点面板「结束录制」。
allowed-tools: Bash, Read
---

# aiqe-web-record

把「正在运行的网页」采成本地文件：每次采集落一组「截图 + DOM 快照」，
按 **模块 / 功能点** 目录归档（不套时间戳批次层），供后续 AI 分析、归档或交给他人分析。

右下角的 SNAP 面板就是**录制控制台**，三个作用：

- **SNAP**：用户在浏览器里点，采一次。
- **授权 AI 采集**：用户点一下，外部命令（AI 的自动采集）才被允许。
- **结束录制**：点一下就关浏览器、结束录制进程、回收会话。

## 何时用它 / 何时不用

**用它** —— 要落盘留档、要批量采多个页面或多个功能点：
- 「采集页面信息，地址 https://xxx」
- 「录一下后台登录页」「把首页和搜索页都存下来」

**不用它** —— 只是想「看一眼页面现在有什么元素」：
用 MCP 浏览器工具 browser_navigate / browser_snapshot（秒回，不落盘）。

## 工作流（五步，每步都有退出条件）

### 第一步：环境校验

一条命令确认 Python / playwright / CLI 都在位：

    python -c "import importlib.metadata as m; print(m.version('playwright'), m.version('aiqe-web-record'))"

期望：playwright **1.57.x**（本机已装好 chromium-1200 内核，**不要**升级 playwright，
否则会去找不存在的 chromium-1243），aiqe-web-record 已安装。

不通过就按 `references/环境与故障排查.md` 处理 —— 缺内核要先问用户，
不要擅自下载几百 MB。

### 第二步：确认目标 URL

用户给了就用；没给就明确问「请提供要采集的页面 URL，例如 https://admin.example.com/login」。
**不要猜** —— URL 错了整次采集作废。

### 第三步：后台启动录制（会话全局唯一）

    start "" /min aiqe-web-record record "<url>" -o "<项目工作空间>"

三条铁律（都是踩过的坑）：

- **-o 传项目工作空间根目录**，CLI 自己会再套一层「AI-信息采集」。
  传成 `<工作空间>/AI-信息采集` 会多套一层，变成 AI-信息采集/AI-信息采集/模块。
- **不要自己写 .bat / .cmd**：批处理中途切代码页会让 cmd 的多字节解析错位，
  把命令行拦腰截断（实测 aiqe-web-record 被截成 eb-record）。
  平台按系统 OEM 码页写临时 .cmd，**中文路径可以直接传**，不要绕道文件工具。
- **URL 里的 % 要写成 %%**：cmd 会把 %xxx 当变量展开。

**启动前必须先查有没有会话在跑**：

    aiqe-web-record status --wait 20

- running=true → 已有会话。**不要重复启动**：`record` 会直接拒绝（退出码 2，
  返回 reason=session already running）。要么接着用现有会话，要么先 `stop`。
- **必须带 --wait**：浏览器启动要几秒，立刻查会拿到「还没写文件」的假阴性
  （reason=no session），容易被误判成「启动失败」而反复重试 —— 每重试一次就多弹一个窗口。

启动后必须再确认一次，再向用户报告：

    aiqe-web-record status --wait 20

running=true 且返回里带 `controlUrl` 才算起来；running=false 说明没起来 ——
先读日志定位原因，**一轮里最多启动一次**。

### 第四步：采集（两条路）

**A. 面板 SNAP** —— 面板能点时，让用户自己在浏览器窗口里填「模块 / 功能点 / 页面描述」
然后点 SNAP。用户自己点的采集**不需要授权**。

**B. 外部命令 snapshot（AI 自动采集）** —— 需要用户先授权：

    aiqe-web-record snapshot --module "<模块>" --func "<功能点>" --desc "<页面描述>"

- `--module` 可用 `-` 分段（`报表-事件分类` → 两级目录），留空则用页面标题兜底。
- `--func` 留空则记为「截图」。
- 返回 JSON：`{"ok":true,"seq":"001","path":"...","batchId":"..."}`。
- **未授权时返回 `{"ok":false,"reason":"not authorized"}`，退出码 3** ——
  这时**不要重试、不要换别的方式绕过**，把「请在浏览器右下角 SNAP 面板点
  「授权 AI 采集」」告诉用户，等用户点完再继续。

两条路产出完全一致（同一个 `_capture`），所以面板坏了不用怕。

### 第五步：结束与收尾

两种方式，任选其一：

- 用户在面板点「结束录制并关闭浏览器」→ 浏览器关闭、录制进程退出、会话回收。
- 命令行：

    aiqe-web-record stop

（用户在对话框点「停止」时，平台会自动收掉这一轮拉起的会话，不必手动 stop。）

## 授权机制（AI 自动采集的闸门）

- 授权只能由**用户在浏览器面板上点**「授权 AI 采集」授予，平台不会自动授予。
- 授权写入 `%LOCALAPPDATA%\aiqe-web-record\authorization.json`，默认有效期 **60 分钟**。
- 授权同时管住两条自动采集通道：`aiqe-web-record snapshot` 和 `aiqe-web-cli start`。
- 面板上点「取消授权」立刻失效；授权状态在面板上实时显示。
- 命令行也能查：`aiqe-web-record auth --status`（`--grant` / `--revoke` 供排错）。

## 产物结构

    <工作空间>/AI-信息采集/<模块分段>/<功能点>/{img,json}/<NNN>.{png,json}

例：`AI-信息采集/报表/事件分类/img/screenshot_001.png`

- 序号在**每个功能点目录内独立**续排：同一功能点再采一次是 002，不会覆盖旧图。
- 每个 json 里带 `batchId` / `collectedAt` / `url`，批次号只是元数据，不再当目录名。
- 一次采集都没发生也会建出目录，回报时要补一句「本次未写入截图」。

## 输出约定

- 中文反馈，四段式：正在打开浏览器 → 正在导航 → 录制进行中 → 等待用户结束。
- 路径用项目相对路径；中文目录名（AI-信息采集）原样保留，不转义。
- 结束后给输出目录，并问一句「接下来需要我帮你分析这些截图和 DOM 吗？」
- **不要**自作主张去分析采集到的内容。

## 排错与边界

未授权、已有会话在跑、一次没采集、中途要暂停 —— 见 `references/环境与故障排查.md`。
