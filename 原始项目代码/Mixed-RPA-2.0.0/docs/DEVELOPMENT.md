# 开发与扩展规范

## 环境

- Windows 10/11
- Node.js 20+
- Python 3.11+
- Electron、React、React Flow、FastAPI、Playwright

初始化：

```powershell
./scripts/bootstrap.ps1 -Lite   # 不安装 PaddleOCR 模型
./scripts/bootstrap.ps1 -Full   # 完整视觉版
```

开发启动：

```powershell
./scripts/dev.ps1
```

## 分支与提交

- `main`：受保护的正式发布分支
- `develop`：集成分支
- `feature/*`、`hotfix/*`
- 提交格式：`[模块] 变更描述`

## 节点开发

1. 在 `workflow-service/app/nodes.py` 实现执行器并注册。
2. 节点返回统一 `NodeResult`，明确成功输出、错误类型与下一连接句柄。
3. 在前端节点面板提供默认参数和编辑器。
4. 扩充 `shared/schema/workflow.schema.json`，字段必须有兼容默认值。
5. 对旧字段在 `migrations.py` 添加幂等迁移。
6. 为成功、失败、重试、超时和迁移路径增加测试。

## 插件开发

插件放置在用户数据目录的 `plugins` 下，通过 `register(registry)` 注册节点。接口与安全约束见 `PLUGIN_SDK.md`。第三方插件和脚本默认视为不可信代码；生产环境应启用沙箱并审查来源。

## 测试与质量门禁

```powershell
./scripts/test.ps1
```

CI 至少执行：Python 编译与 pytest、TypeScript 类型检查、Vitest、JSON Schema 示例校验。涉及视觉定位的变更还需在 Windows 多显示器、100%/125%/150% DPI 环境执行回归。

## 发布

```powershell
./scripts/build.ps1 -Edition Lite
./scripts/build.ps1 -Edition Full
```

Lite 不内置 OCR 模型；Full 包含或外置安装 OCR 模型。版本采用 SemVer，发布时更新 `CHANGELOG.md`、OpenAPI 文件与交付清单。
