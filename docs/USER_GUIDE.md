# Mixed-RPA 2.0 组件使用说明书

> 本文档覆盖 **全部 30 个节点组件**，每个组件包含：功能说明、配置字段详解、JSON 示例、典型应用场景。

---

## 目录

- [第 1 类：流程控制（7 个）](#第-1-类流程控制7-个)
  - [开始 (start)](#1-开始-start)
  - [延时 (delay)](#2-延时-delay)
  - [条件分支 (condition)](#3-条件分支-condition)
  - [循环 (loop)](#4-循环-loop)
  - [列表循环 (foreach)](#5-列表循环-foreach)
  - [并行分支 (parallel)](#6-并行分支-parallel)
  - [子工作流 (subworkflow)](#7-子工作流-subworkflow)
- [第 2 类：浏览器操作（2 个）](#第-2-类浏览器操作2-个)
  - [浏览器操作 (browser_action)](#1-浏览器操作-browser_action)
  - [DOM 定位 (dom_locate)](#2-dom-定位-dom_locate)
- [第 3 类：视觉定位（5 个）](#第-3-类视觉定位5-个)
  - [混合定位 (vision_action)](#1-混合定位-vision_action)
  - [OCR 定位 (ocr_locate)](#2-ocr-定位-ocr_locate)
  - [ORB 定位 (orb_locate)](#3-orb-定位-orb_locate)
  - [桌面视觉操作 (desktop_action)](#4-桌面视觉操作-desktop_action)
  - [窗口管理 (window_action)](#5-窗口管理-window_action)
- [第 4 类：数据处理（5 个）](#第-4-类数据处理5-个)
  - [变量赋值 (set_variable)](#1-变量赋值-set_variable)
  - [CSV 加载 (csv_load)](#2-csv-加载-csv_load)
  - [剪贴板 (clipboard)](#3-剪贴板-clipboard)
  - [文件读取 (file_read)](#4-文件读取-file_read)
  - [文件写入 (file_write)](#5-文件写入-file_write)
- [第 5 类：脚本与高级（7 个）](#第-5-类脚本与高级7-个)
  - [JS 脚本 (js_script)](#1-js-脚本-js_script)
  - [Python 脚本 (python_script)](#2-python-脚本-python_script)
  - [HTTP 请求 (http_request)](#3-http-请求-http_request)
  - [高级等待 (advanced_wait)](#4-高级等待-advanced_wait)
  - [告警通知 (alert)](#5-告警通知-alert)
  - [运行快照 (snapshot)](#6-运行快照-snapshot)
  - [日志 (log)](#7-日志-log)
- [附录：通用配置](#附录通用配置)
  - [变量插值语法](#变量插值语法)
  - [内置函数](#内置函数)
  - [条件表达式](#条件表达式)
  - [前置延时 (preActionDelay)](#前置延时-preactiondelay)

---

# 第 1 类：流程控制（7 个）

---

## 1. 开始 (start)

**功能**：工作流的入口节点。每个工作流至少有一个开始节点。

### 配置字段

无。开始节点不需要任何配置。

### 示例

```json
{}
```

### 说明

- 工作流从开始节点开始执行，沿着连线依次执行后续节点
- 可以有多个开始节点（并行启动）
- 开始节点的断点可以用来调试：在第一个节点前暂停

---

## 2. 延时 (delay)

**功能**：让流程暂停一段时间。用于等待页面加载、模拟人类操作间隔等。

### 配置字段

| 字段 | 必填 | 类型 | 说明 | 默认值 |
|------|:----:|------|------|--------|
| `mode` | ❌ | 字符串 | 延时模式：`fixed`（固定）/ `random`（随机区间）/ `variable`（变量） | `fixed` |
| `milliseconds` | ❌ | 数字 | fixed 模式下的延时毫秒数 | `1000` |
| `minMilliseconds` | ❌ | 数字 | random 模式下限 | `500` |
| `maxMilliseconds` | ❌ | 数字 | random 模式上限 | `1500` |

### 输出变量

| 变量名 | 说明 |
|--------|------|
| `actualDelayMs` | 实际延时毫秒数 |

### 示例 1：固定延时 3 秒

```json
{
  "mode": "fixed",
  "milliseconds": 3000
}
```

### 示例 2：随机延时（模拟人类操作，1~3 秒）

```json
{
  "mode": "random",
  "minMilliseconds": 1000,
  "maxMilliseconds": 3000
}
```

### 典型场景

- 打开网页后等页面加载完成
- 每点击一个按钮后等 500ms 再点下一个
- 配合循环节点刷视频时，每条视频看 N 秒

---

## 3. 条件分支 (condition)

**功能**：根据条件表达式判断走哪条分支。产生 **两条出线**（真 / 假）。

### 配置字段

| 字段 | 必填 | 类型 | 说明 | 默认值 |
|------|:----:|------|------|--------|
| `expression` | ❌ | 字符串 | 条件表达式（支持变量插值） | `value == 'ok'` |
| `defaultValue` | ❌ | 布尔 | 表达式出错时的默认值 | `false` |
| `outputVariable` | ❌ | 字符串 | 结果存储变量名 | `condition` |

### 输出变量

| 变量名 | 说明 |
|--------|------|
| `condition`（或自定义名） | `true` / `false` |

### 示例 1：简单比较

```json
{
  "expression": "count > 10"
}
```

### 示例 2：多条件组合

```json
{
  "expression": "status == 'success' && code == 200"
}
```

### 示例 3：使用内置函数

```json
{
  "expression": "len(items) > 0 && regexMatch(title, '^.*重要.*$')"
}
```

### 连线说明

条件节点有两条出线：
- **真分支**（条件为真时执行）
- **假分支**（条件为假时执行）

在画布上拖动连线时，系统会自动标记哪条是真、哪条是假。

### 典型场景

- 判断某个元素是否存在，存在就点击，不存在就跳过
- 检查登录状态，未登录则跳转登录页
- 根据循环次数决定是否继续

---

## 4. 循环 (loop)

**功能**：重复执行一组子节点。支持按次数循环、无限循环、条件循环。

### 配置字段

| 字段 | 必填 | 类型 | 说明 | 默认值 |
|------|:----:|------|------|--------|
| `mode` | ❌ | 字符串 | 循环模式：`count`（指定次数）/ `infinite`（无限）/ `while`（条件） | `count` |
| `count` | ❌ | 数字 | count 模式下的循环次数 | `3` |
| `expression` | ❌ | 字符串 | while 模式的条件表达式 | — |
| `indexVariable` | ❌ | 字符串 | 当前循环次数存入的变量名 | `loopIndex` |

### 输出变量

| 变量名 | 说明 |
|--------|------|
| `loopIndex`（或自定义名） | 当前循环次数，从 0 开始 |

### 示例 1：循环 10 次

```json
{
  "mode": "count",
  "count": 10,
  "indexVariable": "i"
}
```

### 示例 2：无限循环（抖音刷视频）

```json
{
  "mode": "infinite"
}
```

### 示例 3：条件循环（直到某个变量达到阈值）

```json
{
  "mode": "while",
  "expression": "total < 100"
}
```

### 使用方法

1. 拖一个"循环"节点到画布
2. 把要重复执行的节点拖到**循环节点内部**（或设置 `parent` 属性）
3. 在循环节点内部，子节点之间正常连线

### 典型场景

- 无限循环刷抖音/小红书
- 对 10 个商品分别执行相同操作
- 重试某个操作直到成功（配合条件分支）

---

## 5. 列表循环 (foreach)

**功能**：遍历一个列表（数组），每次取一个元素执行子节点。适合批量处理 CSV 数据、URL 列表等。

### 配置字段

| 字段 | 必填 | 类型 | 说明 | 默认值 |
|------|:----:|------|------|--------|
| `items` | ❌ | 字符串/数组 | 列表变量名（如 `csvRows`）或直接写数组 | `csvRows` |
| `itemVariable` | ❌ | 字符串 | 当前元素存入的变量名 | `row` |
| `indexVariable` | ❌ | 字符串 | 当前索引存入的变量名 | `rowIndex` |

### 输出变量

| 变量名 | 说明 |
|--------|------|
| `row`（或自定义 itemVariable） | 当前遍历的元素 |
| `rowIndex`（或自定义 indexVariable） | 当前索引，从 0 开始 |

### 示例 1：遍历 CSV 数据

```json
{
  "items": "csvRows",
  "itemVariable": "record",
  "indexVariable": "idx"
}
```
> 配合"CSV 加载"节点使用。每个 `record` 是一行数据，如 `{"id": "1", "name": "张三"}`

### 示例 2：遍历 URL 列表

先通过"变量赋值"创建一个 URL 列表：
```json
{
  "name": "urls",
  "value": ["https://a.com", "https://b.com", "https://c.com"],
  "valueType": "array"
}
```
然后列表循环：
```json
{
  "items": "urls",
  "itemVariable": "url"
}
```
在循环内部用 `{{url}}` 引用每个网址。

### 典型场景

- 批量处理 CSV 中的 100 条数据
- 依次打开多个网页做相同操作
- 遍历 API 返回的结果列表

---

## 6. 并行分支 (parallel)

**功能**：同时启动多条分支执行，而不是串行。适合需要监控多个条件的场景。

### 配置字段

| 字段 | 必填 | 类型 | 说明 | 默认值 |
|------|:----:|------|------|--------|
| `mode` | ❌ | 字符串 | 完成模式：`all`（等所有分支）/ `any`（任一完成即结束） | `all` |
| `branches` | ❌ | 数组 | 分支列表，每项是分支起始节点的 ID | `[]` |
| `joinNodeId` | ❌ | 字符串 | 汇合节点 ID | — |
| `mergeStrategy` | ❌ | 字符串 | 变量合并策略：`last_wins` / `namespace` | `last_wins` |

### 示例

```json
{
  "mode": "all",
  "branches": [
    { "startNodeId": "branch-1-node" },
    { "startNodeId": "branch-2-node" }
  ],
  "mergeStrategy": "last_wins"
}
```

### 合并策略说明

| 策略 | 说明 |
|------|------|
| `last_wins` | 所有分支的变量合并，如果变量名冲突，后完成的覆盖先完成的 |
| `namespace` | 每个分支的变量用 `branch0.xxx`、`branch1.xxx` 命名空间隔开，不冲突 |

### 典型场景

- 同时监控页面上的两个弹窗，哪个先出现就处理哪个（`mode: "any"`）
- 同时执行两个独立任务（如一边处理数据一边发请求），最后合并结果（`mode: "all"`）

---

## 7. 子工作流 (subworkflow)

**功能**：调用另一个工作流文件，实现模块化和复用。

### 配置字段

| 字段 | 必填 | 类型 | 说明 | 默认值 |
|------|:----:|------|------|--------|
| `path` | ❌ | 字符串 | 子工作流 JSON 文件路径 | `./examples/control-flow.workflow.json` |
| `workflow` | ❌ | 对象 | 直接嵌入的工作流对象（和 path 二选一） | — |
| `variables` | ❌ | 对象 | 传给子工作流的初始变量 | — |
| `startNodeId` | ❌ | 字符串 | 子工作流起始节点 ID（默认从 start 开始） | — |
| `outputPrefix` | ❌ | 字符串 | 子工作流输出变量的前缀（防止命名冲突） | `""` |

### 示例 1：从文件加载子工作流

```json
{
  "path": "./examples/control-flow.workflow.json",
  "variables": { "input": "hello" },
  "outputPrefix": "child_"
}
```

> 子工作流完成后，它的所有变量会加上前缀 `child_` 传回父工作流。

### 典型场景

- 把"登录"抽成一个子工作流，多个流程复用
- 把复杂的大流程拆分成多个小文件，便于维护
- 通用处理模块（如"发送邮件通知"）做成子工作流供多处调用

---

# 第 2 类：浏览器操作（2 个）

---

## 1. 浏览器操作 (browser_action)

**功能**：控制 Chrome 浏览器执行各种操作：启动、打开网页、点击、输入、提取文字、滚动、截图、执行 JS 等。

> ⚠️ **核心原则：一个节点只做一件事。** 需要多个动作就串联多个节点。

### 动作速查表

| action 值 | 中文 | 做什么 | 必填字段 | 前置 | 输出 |
|-----------|------|--------|---------|------|------|
| `start` | 启动浏览器 | 启动 Chrome（空白页） | 无 | 无 | — |
| `navigate` | 打开网页 | 访问指定 URL | `url` | 已启动 | — |
| `click` | 点击 | 点击页面元素 | `selector` | 已启动 | — |
| `double_click` | 双击 | 双击页面元素 | `selector` | 已启动 | — |
| `input` | 输入文字 | 在输入框输入内容 | `selector`, `text` | 已启动 | — |
| `extract_text` | 提取文字 | 读取元素文本 | `selector` | 已启动 | `browserResult.text` |
| `wait` | 等待元素 | 等元素出现/消失 | `selector` | 已启动 | — |
| `scroll` | 滚动 | 上下左右滚动 | `deltaX`, `deltaY` | 已启动 | — |
| `screenshot` | 截图 | 页面截图 | 无 | 已启动 | `browserResult.imageBase64` |
| `js` | 执行 JS | 页面运行 JavaScript | `code` | 已启动 | `browserResult.result` |
| `close` | 关闭浏览器 | 关闭整个 Chrome | 无 | 已启动 | — |
| `load_environment` | 加载环境 | 加载保存的浏览器环境 | `name` | 已启动 | — |

### 通用字段（所有动作都支持）

| 字段 | 类型 | 说明 | 默认值 |
|------|------|------|--------|
| `sessionId` | 字符串 | 浏览器会话 ID，多开浏览器时用不同 ID 区分 | `default` |
| `preActionDelay` | 对象 | 执行前的随机延时，模拟人类行为 | 见下方 |

### preActionDelay 配置

```json
{
  "preActionDelay": {
    "enabled": true,
    "minMs": 200,
    "maxMs": 500
  }
}
```

| 字段 | 说明 |
|------|------|
| `enabled` | 是否启用前置延时 |
| `minMs` | 最小时长（毫秒） |
| `maxMs` | 最大时长（毫秒） |

---

### ✅ start — 启动浏览器

```json
{
  "action": "start",
  "headless": false,
  "channel": "chrome",
  "locale": "zh-CN"
}
```

| 字段 | 说明 | 默认值 |
|------|------|--------|
| `headless` | 无头模式（不显示窗口） | `false` |
| `channel` | 浏览器：`chrome` / `msedge` | `chrome` |
| `executablePath` | Chrome 可执行文件路径 | 自动探测 |
| `args` | 启动参数数组 | `[]` |

> ⚠️ `start` **只启动浏览器**（打开 `about:blank`），不会访问任何网址。要打开网页请串联 `navigate` 节点。

---

### ✅ navigate — 打开网页

```json
{
  "action": "navigate",
  "url": "https://www.douyin.com/",
  "waitUntil": "domcontentloaded",
  "timeoutMs": 30000
}
```

| 字段 | 说明 | 默认值 |
|------|------|--------|
| `url` | 完整网址（必填） | — |
| `waitUntil` | `load` / `domcontentloaded` / `networkidle` | `domcontentloaded` |
| `timeoutMs` | 超时毫秒 | `30000` |

---

### ✅ click — 点击元素

```json
{
  "action": "click",
  "selector": "#submit-btn",
  "index": 0,
  "force": false,
  "timeoutMs": 10000
}
```

| 字段 | 说明 | 默认值 |
|------|------|--------|
| `selector` | CSS 选择器（必填） | — |
| `index` | 多个匹配时选第几个（从 0 开始） | `0` |
| `force` | 强制点击（即使元素被遮挡） | `false` |
| `timeoutMs` | 等待元素出现超时 | `10000` |

> 💡 获取 CSS 选择器：在 Chrome 中右键元素 → "检查" → 开发者工具里右键高亮行 → "Copy" → "Copy selector"。

---

### ✅ input — 输入文字

```json
{
  "action": "input",
  "selector": "#username",
  "text": "my_username",
  "clear": true,
  "typeHumanLike": false,
  "delayMs": 40
}
```

| 字段 | 说明 | 默认值 |
|------|------|--------|
| `selector` | 输入框 CSS 选择器 | — |
| `text` | 要输入的文字 | — |
| `clear` | 输入前先清空 | `true` |
| `typeHumanLike` | 逐字符模拟人工输入 | `false` |
| `delayMs` | 人工模式下每个字符的间隔 | `40` |

---

### ✅ extract_text — 提取文字

```json
{
  "action": "extract_text",
  "selector": "h1.title",
  "index": 0
}
```

**输出：** `browserResult.text`（字符串）

**使用示例：**
```
提取文字 → 日志(消息: "标题 = {{browserResult.text}}")
```

---

### ✅ wait — 等待元素

```json
{
  "action": "wait",
  "selector": ".loading",
  "state": "hidden",
  "timeoutMs": 10000
}
```

| 字段 | 说明 |
|------|------|
| `state` | `visible`（等出现）/ `hidden`（等消失）/ `attached` / `detached` |

---

### ✅ scroll — 滚动页面

```json
{
  "action": "scroll",
  "deltaX": 0,
  "deltaY": -600
}
```

| 字段 | 说明 |
|------|------|
| `deltaX` | 水平滚动（正=右，负=左） |
| `deltaY` | 垂直滚动（正=下，负=上） |

> 💡 抖音上滑下一个视频：`deltaY: -600`

---

### ✅ screenshot — 截图

```json
{
  "action": "screenshot",
  "fullPage": true
}
```

**输出：** `browserResult.imageBase64`（Base64 图片）

---

### ✅ js — 执行 JavaScript

```json
{
  "action": "js",
  "code": "() => { return document.title; }",
  "sandbox": true,
  "scriptTimeoutMs": 5000
}
```

**输出：** `browserResult.result`

---

### 典型工作流结构

```
开始 → 浏览器操作(start) → 浏览器操作(navigate, url=...)
  → [click / input / extract_text / scroll 等任意操作]
  → 浏览器操作(close)
```

### 常见问题

**Q: 我填了 url 为什么还是空白页？**
因为 `action` 是 `start`。`start` 只管启动，不管导航。需要：
```
浏览器操作(action: "start") → 浏览器操作(action: "navigate", url: "...")
```

---

## 2. DOM 定位 (dom_locate)

**功能**：通过 CSS 选择器在页面上定位元素，和"浏览器操作"的 click/input 类似，但更轻量，只做定位不做动作（或可选动作）。

### 配置字段

| 字段 | 类型 | 说明 |
|------|------|------|
| `action` | 字符串 | 动作：`locate`（仅定位）/ `click` / `input` / `extract_text` |
| `dom` | 对象 | DOM 选择器配置 |
| `dom.selector` | 字符串 | CSS 选择器 |
| `outputVariable` | 字符串 | 结果变量名 | `domResult` |

### 示例

```json
{
  "action": "locate",
  "dom": {
    "selector": "#submit-btn"
  }
}
```

### 与 browser_action 的区别

| 对比项 | browser_action (click) | dom_locate |
|--------|------------------------|------------|
| 前置检查 | 自动检查浏览器是否启动 | 不自动启动浏览器 |
| 适用场景 | 纯网页 DOM 操作 | 作为混合定位的一部分（策略组合） |

> 💡 大多数情况下，直接用 `browser_action` 的 `click` / `input` 更方便。

---

# 第 3 类：视觉定位（5 个）

---

## 1. 混合定位 (vision_action)

**功能**：组合多种定位策略（DOM + OCR + ORB），任一策略成功即完成动作。是本项目最强大的节点，适合复杂界面的自动化。

### 配置字段总览

| 字段 | 类型 | 说明 | 默认值 |
|------|------|------|--------|
| `action` | 字符串 | 定位后的动作：`click` / `input` / `extract` / `locate` / `none` / `hover` / `drag` | `click` |
| `roiMode` | 字符串 | 搜索区域模式：`window` / `screen` / `dom_anchor` / `global` | `window` |
| `retryCount` | 数字 | 重试次数 | `2` |
| `adaptiveVision` | 布尔 | 自适应降低阈值 | `true` |
| `strategies` | 数组 | 启用的策略列表 | 见下方 |
| `roi` | 对象 | 搜索区域坐标 | — |
| `ocrParam` | 对象 | OCR 策略参数 | — |
| `orbParam` | 对象 | ORB 策略参数 | — |
| `preActionDelay` | 对象 | 前置延时 | — |

### strategies（策略数组）

```json
[
  { "type": "dom",  "enabled": true,  "outputVariable": "domResult" },
  { "type": "ocr",  "enabled": true,  "outputVariable": "ocrResult" },
  { "type": "orb",  "enabled": true,  "outputVariable": "orbResult" }
]
```

三种策略按顺序尝试，第一个成功即返回（除非设了 `continueOnSuccess`）。

### roiMode（搜索区域模式）

| 模式 | 说明 | 适用场景 |
|------|------|---------|
| `window` | 相对于目标窗口的区域 | 标准 Windows 桌面应用 |
| `screen` | 绝对屏幕坐标 | 已知精确位置 |
| `dom_anchor` | 相对于某个 DOM 元素 | 网页内的局部区域 |
| `global` | 全屏搜索 | 找不到目标时的兜底（慢） |

### OCR 参数 (ocrParam)

| 字段 | 类型 | 说明 | 默认值 |
|------|------|------|--------|
| `targetText` | 字符串 | 要找的文字 | `"确定"` |
| `matchMode` | 字符串 | 匹配方式：`contains` / `exact` / `startsWith` / `regex` | `"contains"` |
| `resultIndex` | 数字 | 多个结果时选第几个 | `0` |
| `language` | 字符串 | 识别语言：`ch` / `en` | `"ch"` |

### ORB 参数 (orbParam)

| 字段 | 类型 | 说明 | 默认值 |
|------|------|------|--------|
| `threshold` | 数字 | 匹配置信度阈值（0~1），越高越严格 | `0.7` |
| `maxFeature` | 数字 | 最大特征点数 | `800` |
| `assetId` | 字符串 | 素材库中的模板图片 ID | — |
| `templateBase64` | 字符串 | 模板图片的 Base64 | — |

### 示例 1：OCR 点击"登录"按钮

```json
{
  "action": "click",
  "roiMode": "window",
  "strategies": [
    { "type": "ocr", "enabled": true, "outputVariable": "ocrResult" }
  ],
  "ocrParam": {
    "targetText": "登录",
    "matchMode": "contains",
    "language": "ch"
  }
}
```

### 示例 2：先用 DOM，失败了再用 OCR（混合策略）

```json
{
  "action": "click",
  "strategies": [
    { "type": "dom", "enabled": true, "outputVariable": "domResult" },
    { "type": "ocr", "enabled": true, "outputVariable": "ocrResult" }
  ],
  "dom": { "selector": "#login-btn" },
  "ocrParam": { "targetText": "登录", "matchMode": "contains" }
}
```

### 示例 3：ORB 图像匹配（点击某个图标）

```json
{
  "action": "click",
  "roiMode": "screen",
  "strategies": [
    { "type": "orb", "enabled": true, "outputVariable": "orbResult" }
  ],
  "orbParam": {
    "threshold": 0.75,
    "assetId": "我的图标素材ID"
  }
}
```

> 💡 ORB 模板图需要先在右侧"素材"面板采集或导入。

### 输出变量

| 变量名 | 说明 |
|--------|------|
| `visionResult` | 最终结果（含 strategy 类型） |
| `domResult` | DOM 策略结果（如果启用） |
| `ocrResult` | OCR 策略结果（如果启用） |
| `orbResult` | ORB 策略结果（如果启用） |

---

## 2. OCR 定位 (ocr_locate)

**功能**：纯 OCR 定位的简化版。只使用 OCR 策略，不混合其他。配置比 `vision_action` 简单。

### 配置字段

| 字段 | 类型 | 说明 | 默认值 |
|------|------|------|--------|
| `action` | 字符串 | 动作：`locate` / `click` / `input` / `extract` | `locate` |
| `globalSearch` | 布尔 | 是否全屏搜索 | `true` |
| `ocrParam` | 对象 | OCR 参数（同混合定位） | — |
| `outputVariable` | 字符串 | 输出变量名 | `ocrResult` |

### 示例：OCR 点击"确定"

```json
{
  "action": "click",
  "globalSearch": true,
  "ocrParam": {
    "targetText": "确定",
    "matchMode": "contains",
    "language": "ch"
  }
}
```

---

## 3. ORB 定位 (orb_locate)

**功能**：纯 ORB 图像匹配的简化版。只使用 ORB 策略。

### 配置字段

| 字段 | 类型 | 说明 | 默认值 |
|------|------|------|--------|
| `action` | 字符串 | 动作 | `locate` |
| `globalSearch` | 布尔 | 是否全屏搜索 | `true` |
| `orbParam` | 对象 | ORB 参数（同混合定位） | — |
| `outputVariable` | 字符串 | 输出变量名 | `orbResult` |

### 示例

```json
{
  "action": "click",
  "globalSearch": true,
  "orbParam": {
    "threshold": 0.7,
    "maxFeature": 800,
    "assetId": "模板素材ID"
  }
}
```

---

## 4. 桌面视觉操作 (desktop_action)

**功能**：对非浏览器软件（如记事本、微信、企业微信、Photoshop 等）进行视觉自动化。使用 OCR + ORB 策略组合。

### 配置字段

| 字段 | 类型 | 说明 | 默认值 |
|------|------|------|--------|
| `action` | 字符串 | 动作：`click` / `input` / `extract` / `locate` / `hover` / `drag` | `click` |
| `roiMode` | 字符串 | 搜索区域：`screen` / `window` | `screen` |
| `roi` | 对象 | 搜索区域：`x`, `y`, `width`, `height` | — |
| `strategies` | 数组 | 启用的策略（ocr/orb） | ocr + orb |
| `ocrParam` | 对象 | OCR 参数 | — |
| `orbParam` | 对象 | ORB 参数 | — |
| `preActionDelay` | 对象 | 前置延时 | — |

### 示例：在记事本里点击"文件"菜单

```json
{
  "action": "click",
  "roiMode": "window",
  "strategies": [
    { "type": "ocr", "enabled": true }
  ],
  "ocrParam": {
    "targetText": "文件",
    "matchMode": "exact",
    "language": "ch"
  }
}
```

### 典型场景

- 自动化桌面软件（微信发消息、企业微信打卡、Office 操作）
- 对无法用 DOM 选择器的界面进行自动化
- 游戏自动化（配合 ORB 图像匹配）

---

## 5. 窗口管理 (window_action)

**功能**：查找和操作 Windows 桌面窗口（激活、最小化、最大化、关闭、置顶）。⚠️ **仅 Windows 可用**。

### 配置字段

| 字段 | 类型 | 说明 | 默认值 |
|------|------|------|--------|
| `title` | 字符串 | 窗口标题关键词（模糊匹配） | `"Chrome"` |
| `index` | 数字 | 多个匹配时选第几个 | `0` |
| `action` | 字符串 | 动作：见下方 | `"activate"` |

### 动作列表

| action | 说明 |
|--------|------|
| `activate` | 激活窗口（恢复 + 置于前台） |
| `minimize` | 最小化 |
| `maximize` | 最大化 |
| `close` | 关闭窗口 |
| `topmost` | 置顶（始终在最前面） |

### 示例 1：激活 Chrome 窗口

```json
{
  "action": "activate",
  "title": "Chrome"
}
```

### 示例 2：关闭所有记事本

```json
{
  "action": "close",
  "title": "记事本"
}
```

### 输出变量

```json
{
  "window": {
    "handle": 123456,
    "title": "Google Chrome",
    "rect": [100, 100, 900, 700]
  }
}
```

---

# 第 4 类：数据处理（5 个）

---

## 1. 变量赋值 (set_variable)

**功能**：创建或修改工作流中的变量。

### 配置字段

| 字段 | 必填 | 类型 | 说明 | 默认值 |
|------|:----:|------|------|--------|
| `name` | ✅ | 字符串 | 变量名 | `"variable"` |
| `value` | ❌ | 任意 | 变量值（支持变量插值） | `""` |
| `valueType` | ❌ | 字符串 | 类型声明：`string` / `number` / `integer` / `boolean` / `array` / `dictionary` / `null` | `"string"` |

### 示例 1：简单字符串

```json
{
  "name": "username",
  "value": "张三",
  "valueType": "string"
}
```

### 示例 2：数字

```json
{
  "name": "total",
  "value": 100,
  "valueType": "number"
}
```

### 示例 3：数组（配合列表循环）

```json
{
  "name": "urls",
  "value": ["https://a.com", "https://b.com"],
  "valueType": "array"
}
```

### 示例 4：对象

```json
{
  "name": "user",
  "value": { "name": "张三", "age": 25 },
  "valueType": "dictionary"
}
```

### 示例 5：基于已有变量计算

```json
{
  "name": "nextIndex",
  "value": "{{loopIndex + 1}}",
  "valueType": "integer"
}
```

---

## 2. CSV 加载 (csv_load)

**功能**：读取 CSV 文件，输出为数组（每一行是一个对象）。

### 配置字段

| 字段 | 必填 | 类型 | 说明 | 默认值 |
|------|:----:|------|------|--------|
| `path` | ✅ | 字符串 | CSV 文件路径 | `"./data.csv"` |
| `encoding` | ❌ | 字符串 | 文件编码 | `"utf-8-sig"` |
| `outputVariable` | ❌ | 字符串 | 输出变量名 | `"csvRows"` |

### 示例

```json
{
  "path": "./data/users.csv",
  "outputVariable": "users"
}
```

### CSV 文件示例（users.csv）

```csv
id,name,email
1,张三,zhangsan@example.com
2,李四,lisi@example.com
3,王五,wangwu@example.com
```

### 输出

`users` 变量为：
```json
[
  { "id": "1", "name": "张三", "email": "zhangsan@example.com" },
  { "id": "2", "name": "李四", "email": "lisi@example.com" },
  { "id": "3", "name": "王五", "email": "wangwu@example.com" }
]
```

### 典型用法

配合"列表循环"节点批量处理：
```
CSV加载 → 列表循环(users → user) → ...处理每个 user...
```

---

## 3. 剪贴板 (clipboard)

**功能**：读取或写入系统剪贴板。

### 配置字段

| 字段 | 必填 | 类型 | 说明 | 默认值 |
|------|:----:|------|------|--------|
| `action` | ❌ | 字符串 | `read` / `write` | `"read"` |
| `value` | ❌ | 字符串 | write 模式下要写入的内容 | `""` |
| `outputVariable` | ❌ | 字符串 | read 模式输出变量名 | `"clipboard"` |

### 示例 1：读取剪贴板

```json
{
  "action": "read"
}
```
输出：`clipboard` = 剪贴板内容

### 示例 2：写入剪贴板

```json
{
  "action": "write",
  "value": "{{extractedText}}"
}
```

---

## 4. 文件读取 (file_read)

**功能**：读取文本文件内容。

### 配置字段

| 字段 | 必填 | 类型 | 说明 | 默认值 |
|------|:----:|------|------|--------|
| `path` | ✅ | 字符串 | 文件路径 | `"./input.txt"` |
| `encoding` | ❌ | 字符串 | 文件编码 | `"utf-8"` |
| `format` | ❌ | 字符串 | `text` / `json` | `"text"` |
| `outputVariable` | ❌ | 字符串 | 输出变量名 | `"fileContent"` |

### 示例 1：读取文本

```json
{
  "path": "./notes.txt",
  "outputVariable": "notes"
}
```

### 示例 2：读取 JSON 并自动解析

```json
{
  "path": "./config.json",
  "format": "json",
  "outputVariable": "config"
}
```

---

## 5. 文件写入 (file_write)

**功能**：向文件写入内容。

### 配置字段

| 字段 | 必填 | 类型 | 说明 | 默认值 |
|------|:----:|------|------|--------|
| `path` | ✅ | 字符串 | 文件路径 | `"./output.txt"` |
| `content` | ❌ | 任意 | 要写入的内容（支持变量插值） | `""` |
| `append` | ❌ | 布尔 | 追加模式（`true`）还是覆盖（`false`） | `false` |
| `format` | ❌ | 字符串 | `text` / `json` | `"text"` |
| `encoding` | ❌ | 字符串 | 文件编码 | `"utf-8"` |

### 示例 1：覆盖写入文本

```json
{
  "path": "./result.txt",
  "content": "处理完成，共 {{total}} 条数据",
  "append": false
}
```

### 示例 2：追加日志（在循环中用）

```json
{
  "path": "./run.log",
  "content": "[{{date('YYYY-MM-DD HH:mm:ss')}}] 处理了第 {{rowIndex}} 项\n",
  "append": true
}
```

### 示例 3：写入 JSON

```json
{
  "path": "./output/result.json",
  "content": { "status": "ok", "data": "{{result}}" },
  "format": "json"
}
```

---

# 第 5 类：脚本与高级（7 个）

---

## 1. JS 脚本 (js_script)

**功能**：在浏览器页面中执行 JavaScript 代码。可以访问页面 DOM、调用浏览器 API。

### 配置字段

| 字段 | 必填 | 类型 | 说明 | 默认值 |
|------|:----:|------|------|--------|
| `code` | ❌ | 字符串 | JS 函数体（必须是可调用的函数或箭头函数） | `"() => document.title"` |
| `argument` | ❌ | 任意 | 传给函数的参数 | — |
| `sandbox` | ❌ | 布尔 | 沙箱模式（限制网络/存储等危险 API） | `true` |
| `scriptTimeoutMs` | ❌ | 数字 | 脚本超时毫秒 | `5000` |
| `outputVariable` | ❌ | 字符串 | 输出变量名 | `"scriptResult"` |

### 示例 1：获取页面标题

```json
{
  "code": "() => document.title"
}
```

### 示例 2：点击按钮（用 JS 绕过选择器问题）

```json
{
  "code": "() => { document.querySelector('#submit').click(); }"
}
```

### 示例 3：提取页面所有链接

```json
{
  "code": "() => Array.from(document.querySelectorAll('a')).map(a => a.href)"
}
```

### 示例 4：带参数

```json
{
  "code": "(selector) => document.querySelector(selector)?.textContent",
  "argument": "h1.title"
}
```

### 输出

`scriptResult` = 函数的返回值

### 注意事项

- 代码必须是一个函数（`() => ...` 或 `function() { ... }`）
- 沙箱模式下无法使用 `fetch`、`localStorage`、`XMLHttpRequest` 等
- 需要网络请求请用 `http_request` 节点

---

## 2. Python 脚本 (python_script)

**功能**：执行 Python 代码。可以访问工作流变量，做复杂的数据处理。

### 配置字段

| 字段 | 必填 | 类型 | 说明 | 默认值 |
|------|:----:|------|------|--------|
| `code` | ❌ | 字符串 | Python 代码 | `"result = variables.get('value')"` |
| `sandbox` | ❌ | 布尔 | 沙箱模式（限制文件/网络/系统调用） | `true` |
| `scriptTimeoutMs` | ❌ | 数字 | 脚本超时毫秒 | `5000` |
| `mergeVariables` | ❌ | 布尔 | 是否把脚本中修改的变量合并回工作流 | `true` |
| `outputVariable` | ❌ | 字符串 | `result` 变量的输出名 | `"scriptResult"` |

### 可用内置变量

在 Python 代码中可以直接使用：

| 变量名 | 说明 |
|--------|------|
| `variables` | 工作流全局变量字典（读写） |
| `result` | 赋值给此变量作为节点输出 |
| `node_config` | 当前节点配置 |

### 示例 1：简单计算

```json
{
  "code": "a = variables.get('a', 0)\nb = variables.get('b', 0)\nresult = a + b\nvariables['sum'] = result"
}
```

### 示例 2：字符串处理

```json
{
  "code": "text = variables.get('text', '')\nresult = text.upper().strip()\nvariables['cleanText'] = result"
}
```

### 示例 3：JSON 解析

```json
{
  "code": "import json\ndata = json.loads(variables.get('raw', '{}'))\nresult = data.get('items', [])\nvariables['itemCount'] = len(result)"
}
```

### 安全说明

- `sandbox: true` 时：禁止文件 I/O、网络请求、系统命令、导入危险模块（`os`、`subprocess` 等）
- `sandbox: false` 时：无限制，但需要显式设置 `allowUnsafe: true`
- 建议默认开沙箱，仅在需要时才关闭

---

## 3. HTTP 请求 (http_request)

**功能**：发送 HTTP 请求（GET / POST / PUT / DELETE 等），调用 API。

### 配置字段

| 字段 | 必填 | 类型 | 说明 | 默认值 |
|------|:----:|------|------|--------|
| `method` | ❌ | 字符串 | HTTP 方法 | `"GET"` |
| `url` | ✅ | 字符串 | 请求 URL | `"https://example.com"` |
| `headers` | ❌ | 对象 | 请求头 | — |
| `params` | ❌ | 对象 | URL 查询参数（会自动编码） | — |
| `json` | ❌ | 对象 | JSON 请求体（自动设置 Content-Type） | — |
| `body` | ❌ | 字符串 | 原始请求体（与 json 二选一） | — |
| `timeoutSeconds` | ❌ | 数字 | 超时秒数 | `30` |
| `raiseForStatus` | ❌ | 布尔 | 非 2xx 状态码时是否报错 | `true` |
| `outputVariable` | ❌ | 字符串 | 输出变量名 | `"httpResponse"` |

### 示例 1：GET 请求

```json
{
  "method": "GET",
  "url": "https://api.example.com/users",
  "params": { "page": 1, "size": 10 }
}
```

### 示例 2：POST JSON

```json
{
  "method": "POST",
  "url": "https://api.example.com/login",
  "headers": { "Content-Type": "application/json" },
  "json": { "username": "{{username}}", "password": "{{password}}" }
}
```

### 示例 3：带 Token 的请求

```json
{
  "method": "GET",
  "url": "https://api.example.com/profile",
  "headers": { "Authorization": "Bearer {{token}}" }
}
```

### 输出

`httpResponse` 变量：
```json
{
  "status": 200,
  "headers": { "content-type": "application/json" },
  "text": "{\"name\":\"张三\"}",
  "json": { "name": "张三" }
}
```

### 后续使用

```
HTTP请求 → 条件分支(expression: "httpResponse.status == 200")
  → 真：日志(消息: "{{httpResponse.json.name}}")
  → 假：日志(消息: "请求失败：{{httpResponse.status}}")
```

---

## 4. 高级等待 (advanced_wait)

**功能**：比"延时"更智能的等待。可以等某个 DOM 元素出现、等 URL 变化、等某个文字出现在屏幕上、等网络空闲等。

### 配置字段

| 字段 | 必填 | 类型 | 说明 | 默认值 |
|------|:----:|------|------|--------|
| `kind` | ❌ | 字符串 | 等待类型（见下表） | `"dom"` |
| `timeoutMs` | ❌ | 数字 | 超时毫秒 | `10000` |
| `outputVariable` | ❌ | 字符串 | 输出变量名 | `"waitResult"` |

### kind 类型列表

| kind | 说明 | 额外字段 |
|------|------|---------|
| `dom` | 等 DOM 元素出现/消失 | `selector`, `state`(visible/hidden) |
| `url` | 等 URL 变化 | `pattern`（正则） |
| `network_idle` | 等网络请求停止 | — |
| `text` | 等屏幕上出现/消失某段文字（OCR） | `ocrParam` 配置，`state`(appear/disappear) |
| `icon` | 等屏幕上出现/消失某张图片（ORB） | `orbParam` 配置，`state`(appear/disappear) |
| `api` / `response` | 等某个 API 响应 | `urlPattern` |

### 示例 1：等加载动画消失

```json
{
  "kind": "dom",
  "selector": ".loading-spinner",
  "state": "hidden",
  "timeoutMs": 15000
}
```

### 示例 2：等跳转到成功页

```json
{
  "kind": "url",
  "pattern": "/success$",
  "timeoutMs": 10000
}
```

### 示例 3：等屏幕上出现"登录成功"文字

```json
{
  "kind": "text",
  "state": "appear",
  "payload": {
    "targetText": "登录成功",
    "matchMode": "contains",
    "language": "ch"
  },
  "timeoutMs": 10000
}
```

### 典型场景

- 点击提交后等页面跳转（不要硬写 5 秒延时）
- 等弹窗出现后再操作
- 等某个 AJAX 加载完再提取数据
- 比"延时"节点高效得多，不会浪费时间

---

## 5. 告警通知 (alert)

**功能**：在出现异常或关键节点时发送通知。支持日志、弹窗、HTTP Webhook 三种方式。

### 配置字段

| 字段 | 必填 | 类型 | 说明 | 默认值 |
|------|:----:|------|------|--------|
| `method` | ❌ | 字符串 | 通知方式：`log` / `popup` / `http` | `"log"` |
| `message` | ❌ | 字符串 | 通知内容（支持变量插值） | `"{{lastError.message}}"` |
| `title` | ❌ | 字符串 | popup 模式的标题 | `"Mixed-RPA 告警"` |
| `path` | ❌ | 字符串 | log 模式的日志文件路径 | `"./alerts.log"` |
| `url` | ❌ | 字符串 | http 模式的 Webhook URL | — |
| `timeoutSeconds` | ❌ | 数字 | http 模式超时 | `10` |
| `includeVariables` | ❌ | 布尔 | http 模式是否附带工作流变量 | `false` |

### 示例 1：写入日志文件

```json
{
  "method": "log",
  "message": "处理失败：{{lastError.message}}",
  "path": "./errors.log"
}
```

### 示例 2：Windows 弹窗提醒

```json
{
  "method": "popup",
  "title": "任务完成",
  "message": "所有数据处理完毕！"
}
```

### 示例 3：发送到飞书/企业微信 Webhook

```json
{
  "method": "http",
  "url": "https://open.feishu.cn/open-apis/bot/v2/hook/xxx",
  "message": "【告警】工作流失败：{{lastError.message}}",
  "includeVariables": true
}
```

---

## 6. 运行快照 (snapshot)

**功能**：保存当前工作流的运行状态快照。后续可以从快照恢复继续执行（断点续跑）。

### 配置字段

无。不需要任何配置。

### 示例

```json
{}
```

### 输出

| 变量名 | 说明 |
|--------|------|
| `snapshotId` | 快照 ID，可用于恢复执行 |

### 典型场景

- 在长流程的关键节点后保存快照，防止中途失败从头开始
- 调试时在某个节点前打快照，可以反复从这里重试

> 💡 快照会自动包含：所有变量值、已执行到哪个节点、运行时间等信息。

---

## 7. 日志 (log)

**功能**：在运行日志中输出一条消息，方便调试和观察进度。

### 配置字段

| 字段 | 必填 | 类型 | 说明 | 默认值 |
|------|:----:|------|------|--------|
| `message` | ❌ | 字符串 | 日志内容（支持变量插值） | `"日志消息"` |
| `level` | ❌ | 字符串 | 日志级别：`debug` / `info` / `warning` / `error` | `"info"` |

### 示例 1：简单消息

```json
{
  "message": "开始处理第 {{loopIndex}} 项...",
  "level": "info"
}
```

### 示例 2：输出变量值

```json
{
  "message": "提取结果：标题 = {{browserResult.text}}，耗时 {{actualDelayMs}}ms",
  "level": "info"
}
```

### 示例 3：错误日志

```json
{
  "message": "处理失败：{{lastError.message}}",
  "level": "error"
}
```

---

# 附录：通用配置

---

## 变量插值语法

在任何节点的配置字段（字符串类型）中，使用 `{{变量名}}` 即可插入变量值。

```
"当前用户：{{username}}，第 {{loopIndex}} 次"
"处理了 {{len(items)}} 条数据"
"标题：{{browserResult.text}}"
```

支持嵌套属性：
```
"用户：{{user.profile.name}}"
```

支持表达式计算：
```
"下一个：{{index + 1}}"
"合计：{{price * quantity}}"
```

---

## 内置函数

| 函数 | 说明 | 示例 |
|------|------|------|
| `date(format)` | 日期格式化 | `{{date('YYYY-MM-DD HH:mm:ss')}}` |
| `urlEncode(str)` | URL 编码 | `{{urlEncode(query)}}` |
| `base64Encode(str)` | Base64 编码 | — |
| `md5(str)` | MD5 哈希 | — |
| `jsonParse(str)` | 解析 JSON 字符串 | — |
| `jsonStringify(obj)` | 对象序列化 JSON | — |
| `regexMatch(str, pattern)` | 正则匹配，返回布尔 | `{{regexMatch(text, '^\\d+$')}}` |
| `replace(str, from, to)` | 字符串替换 | `{{replace(title, ' ', '_')}}` |
| `toUpper(str)` | 转大写 | `{{toUpper(name)}}` |
| `toLower(str)` | 转小写 | `{{toLower(email)}}` |
| `trim(str)` | 去首尾空格 | `{{trim(input)}}` |
| `len(obj)` | 长度（数组/字符串） | `{{len(csvRows)}}` |
| `random(min, max)` | 随机数 | `{{random(1, 100)}}` |

---

## 条件表达式

在 `condition` 节点和条件断点中使用 JavaScript 风格的表达式。

### 比较运算

```javascript
value > 10
count >= 100
status == 'ok'
status != 'error'
```

### 逻辑运算

```javascript
a > 0 && b < 100          // 且
status == 'success' || code == 200  // 或
!(failed)                   // 非
```

### 函数调用

```javascript
len(items) > 0
regexMatch(title, '^.*重要.*$')
date('HH') >= 9 && date('HH') < 18
```

---

## 前置延时 (preActionDelay)

所有支持操作的节点（浏览器操作、视觉定位等）都支持前置延时，用于模拟人类操作的随机间隔，防止被检测为机器人。

```json
{
  "action": "click",
  "selector": "#btn",
  "preActionDelay": {
    "enabled": true,
    "minMs": 200,
    "maxMs": 500
  }
}
```

每次执行时，会在 `minMs` 和 `maxMs` 之间随机选一个值等待。

也可以在工作流的全局配置中定义行为档案（behaviorProfiles），然后用档案名引用：
```json
{
  "preActionDelay": "quick"   // 或 "stealth"
}
```

内置档案：
- `quick`: 20~80ms（快速）
- `stealth`: 250~900ms（更像人类）
