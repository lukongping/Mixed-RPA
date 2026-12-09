# Mixed-RPA 2.0.0 交付测试报告

日期：2026-08-03

## 已执行

|检查项|结果|
|---|---|
|Workflow Service pytest|12 passed|
|Vision Service pytest|3 passed|
|Python compileall|通过|
|Workflow JSON Schema 2.0 自校验|通过|
|4 个 1.x/2.0 示例工作流 Schema 校验|通过|
|Workflow OpenAPI 生成|40 paths|
|Vision OpenAPI 生成|12 paths|
|Frontend TypeScript 源码级检查|通过（依赖声明桩）|
|Browser Service TypeScript 源码级检查|通过（依赖声明桩）|
|Electron TypeScript 源码级检查|通过（依赖声明桩）|
|JSON/package 配置解析|通过|

## 覆盖重点

- 旧 Schema 迁移和默认 `DOM → OCR → ORB` 顺序。
- 类型化变量、表达式容错和条件断点。
- 固定/随机延时及全局跳过。
- 策略嵌套、错误分类重试、脚本沙箱超时。
- AES-GCM 加解密、版本差异、Cron 解析。
- ORB 自适应和多匹配基础行为。

## 环境限制

本次交付环境为 Linux 沙箱，内部 npm 镜像缺少部分公开包，无法执行真实 `npm install`、Vitest、Playwright Chromium 下载和 Electron Builder。TypeScript 使用本地编译器与依赖声明桩完成源码检查。Windows API、Per-Monitor DPI、多显示器、真实 PaddleOCR 模型、浏览器录制及 portable 安装包应在 Windows 10/11 验收机按 `scripts/test.ps1` 和 `scripts/build.ps1` 继续验证。
