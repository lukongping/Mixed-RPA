# Mixed-RPA 插件 SDK

插件是放置于 `%USERPROFILE%/.mixed-rpa/data/plugins` 的 Python 文件。文件必须导出 `register(registry)`，向节点执行器注册表写入实例。执行器需要异步 `execute(node, context)` 方法并返回 `app.nodes.Result`。

```python
from app.nodes import Result

class UppercaseNode:
    async def execute(self, node, context):
        value = str(context.variables.get(node.config.get("inputVariable", "text"), ""))
        name = node.config.get("outputVariable", "upperText")
        return Result(outputs={name: value.upper()})

def register(registry):
    registry["uppercase"] = UppercaseNode()
```

插件运行在 Workflow Service 进程内，拥有该进程权限。仅安装可信插件；需要强隔离的扩展应通过 HTTP 微服务节点调用。
