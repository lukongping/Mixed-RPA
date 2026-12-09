# Mixed-RPA 2.0.0

Windows 10/11 可视化混合定位自动化平台。工程采用 Electron/React 前端、FastAPI 工作流服务、Playwright 浏览器服务、Python 视觉服务的前后端分离架构。工作流 Schema 2.0 对 1.x 文件执行自动迁移，保留未知扩展字段。

## 定位与视觉能力

- 自定义 DOM、OCR、ORB 策略开关和顺序；任一策略成功即可完成动作。
- 每种定位策略独立输出变量；支持 ORB 命中区域作为后续 OCR 子 ROI。
- ROI 支持浏览器/窗口相对、固定屏幕坐标、DOM 锚点相对和全屏检索。
- 屏蔽 ROI、OCR/ORB 标注预览、结果排序、自定义词典、多语言和灰度/彩色模式。
- ORB 多尺度匹配、阈值下调和特征点扩增自适应重试。
- PaddleOCR 按语言懒加载、空闲卸载；模型可作为外置包安装。

## 工作流与调试

- 画布多选、复制、粘贴、删除、自动排版、关键词搜索、节点颜色与备注。
- 普通断点、条件断点、单步执行、失败路由、按错误类型重试。
- 固定/随机区间延时、变量插值、全局忽略延时和人机行为策略模板。
- 类型化变量、日期/URL/Base64/MD5/JSON/正则/字符串内置函数及容错表达式。
- 并行分支：等待全部或任意分支完成；变量支持覆盖或命名空间合并。
- 运行上下文快照、崩溃后恢复 API、节点耗时和视觉耗时统计、JSON 运行报告。
- 日志分级、节点 ID 绑定、点击定位、JSONL 滚动文件和失败截图。

## 平台模块

- 素材资源中心：模板去重、分类、共享、引用和清理。
- 工作流版本快照、历史列表、节点/连线差异比较和回滚数据接口。
- AES-GCM 加密、PBKDF2 密钥派生、只读策略和运行密码。
- 内置 Cron/周期调度及 Windows 任务计划程序封装。
- 智能录制：选择器稳定性评分，不稳定 DOM 自动生成混合定位候选节点。
- iframe、开放 Shadow DOM、网络响应等待、请求拦截、环境模板和弹窗规则。
- 鼠标悬浮、拖拽、滑块、贝塞尔轨迹、随机按压时长和逐字符键盘输入。
- Python 脚本独立进程沙箱与强制超时；JS 脚本超时和网络/存储 API 限制模式。
- 告警节点：弹窗、本地文件和 HTTP 回调。
- 桌面视觉动作、窗口管理、全局识别，适用于非浏览器 Windows 软件。
- 插件管理 API、离线插件目录、SDK 文档和样例插件。
- Web 构建可直接作为远程编辑器连接引擎；分布式 Agent 注册、心跳与任务队列 API。
- 中英文基础 i18n；离线启发式流程优化、自然语言生成基础流程和失败诊断。

## 开发环境

- Windows 10/11
- Python 3.11
- Node.js 20 或 22

精简版依赖：

```powershell
./scripts/bootstrap.ps1 -Lite
./scripts/dev.ps1
```

完整版 OCR：

```powershell
./scripts/bootstrap.ps1
./scripts/dev.ps1
```

默认端口：Workflow `8765`、Vision `8766`、Browser `8767`、Vite `5173`。

## 测试

```powershell
./scripts/test.ps1
```

Python 回归测试覆盖工作流执行、Schema 迁移、表达式容错、条件断点、延时跳过、脚本沙箱、加密、版本差异和 ORB 自适应策略。Node 工程包含 Store 和 Browser Manager 基础测试。

## Windows 绿色版构建

```powershell
./scripts/build.ps1 -Edition Lite
./scripts/build.ps1 -Edition Full
```

- `Lite`：不打包 PaddleOCR，适合 DOM、脚本和基础 ORB 场景。
- `Full`：包含 PaddleOCR Python 组件，并复制 `vision-service/models` 下的外置模型。

## 外置 OCR 模型

模型目录约定：

```text
vision-service/models/<language>/det/
vision-service/models/<language>/rec/
vision-service/models/<language>/cls/
```

也可通过 `POST /models/install` 上传 ZIP 模型包并校验 SHA-256。未提供外置模型时，PaddleOCR 按其自身配置解析模型。

## Web 远程编辑器

前端是标准 Vite Web 应用。构建时配置：

```powershell
$env:VITE_WORKFLOW_URL="https://engine.example.com"
$env:VITE_WORKFLOW_WS="wss://engine.example.com/ws/runtime"
npm --workspace frontend run build
```

生产部署必须在 Workflow/Browser/Vision 服务前增加 TLS、身份认证、授权和网络隔离。本仓库的开发 CORS 配置允许全部来源，不应直接暴露到公网。

## CLI

```powershell
python workflow-service/cli.py run examples/v2-nested-location.workflow.json
```

## 安全边界

脚本沙箱用于降低导入不可信流程的风险，但不应被视为强对抗安全边界。高风险环境应在低权限 Windows 账户、容器或虚拟机中运行执行引擎。只读策略是产品层策略，无法阻止拥有源码或本机管理员权限的用户修改程序。

License: AGPL-3.0-or-later。
