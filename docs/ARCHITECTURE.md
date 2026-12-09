# 架构设计 2.0

```text
Electron / Web React Editor
        │ HTTP + WebSocket
Workflow Service ── Browser Service ── Chromium processes/sessions
        │
        ├── Vision Service ── OCR / ORB / Capture / Input
        ├── Asset / Version / Schedule / Security stores
        ├── Runtime snapshots / logs / reports
        └── Plugin and distributed-agent control plane
```

工作流服务是编排边界，浏览器与视觉服务不直接修改工作流变量。Browser Manager 每个 `sessionId` 启动独立 Playwright Browser 进程；Vision Service 独立加载 OCR 模型。前端可由 Electron 托管，也可构建为 Web 静态资源连接远程服务。

持久化默认位于 `%USERPROFILE%/.mixed-rpa`，可通过 `MIXED_RPA_HOME`、`MIXED_RPA_DATA_DIR`、`MIXED_RPA_RUNTIME_DIR` 等环境变量覆盖。
