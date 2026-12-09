# 功能实现矩阵 2.0

|领域|状态|主要实现|
|---|---|---|
|ROI 三坐标模式、DOM 锚点、全屏、屏蔽区|已实现|Vision Capture、Browser screen-rect、前端 ROI 工具|
|画布多选/复制/删除/排版/搜索/颜色|已实现|Zustand Store、React Flow|
|随机延时、变量延时、全局跳过|已实现|Delay Executor、WorkflowConfig|
|自由混合定位及嵌套子 ROI|已实现|VisionAction `strategies[]`|
|条件断点、错误分类重试、滚动重试|已实现|Runtime、Expression|
|类型变量和内置函数|已实现|Expression 模块|
|日志滚动、指标、快照续跑|已实现|JsonRunLogger、Metrics、SnapshotStore|
|ORB 自适应、多匹配、OCR 词典/多语言|已实现|Vision Service|
|iframe/Shadow DOM、网络等待/拦截|已实现|Browser Service|
|鼠标悬浮/拖拽/按压随机|已实现|Vision Input|
|脚本沙箱和超时|已实现|Python 子进程、JS 超时限制|
|素材中心、版本、定时、加密、告警|已实现|Workflow 平台模块|
|并行分支|已实现|Parallel Executor|
|桌面视觉自动化|已实现基础能力|desktop_action、window_action|
|Web 远程编辑器|已实现部署形态|Vite Web 构建、远程 URL 配置|
|插件生态|已实现离线管理和 SDK|PluginManager、API、样例|
|AI 辅助|已实现离线启发式基础版|优化、生成、诊断 API|
|分布式调度|已实现基础控制面|Agent 注册/心跳/任务拉取|
|中英文 i18n|已实现基础界面|前端词典；深层参数仍以配置键为主|
