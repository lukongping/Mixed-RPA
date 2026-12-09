# Mixed-RPA 2.0 增量实现说明

## 兼容策略

`migrations.py` 将 1.x 工作流升级至 2.0：旧延时节点补充 `mode=fixed`；旧视觉节点根据 `dom` 和 `visionOrder` 生成显式策略列表；默认顺序保持 DOM→OCR→ORB。所有 Pydantic 模型和 JSON Schema 允许扩展字段，插件字段不会被清除。

## P0 实现映射

- ROI：`roiMode=window|screen|dom_anchor|global`，`excludeRois` 屏蔽区域。
- 画布：多选、复制粘贴、删除、自动布局、搜索、颜色、备注。
- 条件断点：`conditionalBreakpoint` 支持等于、包含、大小比较、truthy、表达式。
- 延时：固定/随机、插值、全局跳过、实际等待日志。
- 混合定位：`strategies[]` 支持启用、排序、独立输出、连续链和子 ROI。
- 重试：`retryPolicy.byErrorType` 区分网络、目标不存在、低置信度和安全错误。
- 日志/监控：节点绑定、滚动 JSONL、失败截图、指标报告。
- 视觉：ORB 自适应、多语言 OCR、词典、灰度/彩色、懒加载、排序。
- 人机行为：前置随机延时、按压时长、悬浮、拖拽和滑块。
- 脚本安全：Python 隔离进程、AST 限制、超时终止；JS 超时和 API 关键字限制。

## P1 实现映射

素材库、智能录制、并行分支、版本快照和差异、Cron/Windows 计划任务、AES 加密与只读策略、全屏识别、告警节点、iframe/Shadow DOM、网络响应等待/拦截、浏览器环境模板和弹窗规则均已提供服务接口及基础 UI。

## P2 实现映射

- 桌面自动化：`desktop_action` + `window_action` + 全局/屏幕 ROI。
- Web 编辑器：前端可独立 Web 部署并通过环境变量连接远程引擎。
- 插件生态：插件启停/安装/卸载 API、SDK 和样例。
- AI 辅助：本地启发式优化、基础自然语言生成、运行指标诊断。未绑定外部大模型。
- 分布式：Agent 注册、心跳、能力匹配和任务拉取基础 API。
- 快照续跑、浏览器多会话进程隔离、可观测性、Lite/Full 打包和中英文基础 i18n。

## 仍需目标设备验收的项目

Windows DPI、多显示器、不同浏览器窗口边框、PaddleOCR 模型兼容性、打包体积、杀毒软件误报、Windows 任务计划权限及真实站点风控行为必须在目标 Windows 10/11 设备执行集成和长期稳定性测试。
