# API 概要

完整 OpenAPI 文件：`docs/openapi-workflow.json`、`docs/openapi-vision.json`。Browser Service 使用 Express，接口列于本文件。

## Workflow Service :8765

### 运行控制

- `POST /api/workflow/migrate|import|export|load|start|pause|resume|step|stop`
- `GET /api/workflow/status`
- `WS /ws/runtime`

### 运行数据

- `GET /api/runtime/metrics`
- `GET /api/runtime/snapshots`
- `GET /api/runtime/snapshots/{id}`

### 素材、版本和安全

- `GET|POST /api/assets`，`GET|PATCH|DELETE /api/assets/{id}`
- `POST /api/assets/import|cleanup`
- `POST /api/versions`，`GET /api/versions/{workflowId}`
- `GET /api/versions/{workflowId}/{versionId}`
- `POST /api/versions/{workflowId}/{versionId}/rollback`、`POST /api/versions/diff`
- `POST /api/security/encrypt|decrypt`

### 平台能力

- `GET|POST|DELETE /api/schedules`
- `GET /api/plugins`、`POST /api/plugins/install|toggle`、`DELETE /api/plugins/{name}`
- `POST /api/ai/optimize|diagnose|generate`
- `GET|POST /api/agents...`

## Vision Service :8766

- `POST /capture_roi`
- `POST /ocr/scan|unload`
- `POST /orb/match`
- `POST /input/click|hover|drag|key`
- `POST /window/rect`
- `GET /models/status`、`POST /models/install`

## Browser Service :8767

- 浏览器：`/browser/start|close|storage-state`
- DOM：`/dom/click|double-click|hover|drag|input|text|wait|screen-rect|action`
- 页面：`/page/navigate|evaluate|scroll|wait-url|wait-load-state|screenshot|auto-close-popups`
- 网络：`/network/wait-response|intercepts`
- 环境：`GET /environments`、`POST /environment/save|load`、`DELETE /environment/:name`
- 录制：`/record/start|stop`

所有 REST 响应使用 `{code,msg,data}`。开发模式 CORS 为 `*`；远程部署必须置于认证网关后。
