from app.nodes import Result


class UppercaseNode:
    async def execute(self, node, context):
        value = str(context.variables.get(node.config.get("inputVariable", "text"), ""))
        name = node.config.get("outputVariable", "upperText")
        return Result(outputs={name: value.upper()})


def register(registry):
    registry["uppercase"] = UppercaseNode()
