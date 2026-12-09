"""Isolated Python script runner. Receives a JSON request on stdin and emits JSON."""
from __future__ import annotations

import ast
import json
import math
import re
import statistics
import sys
from typing import Any


_BLOCKED_NODES = (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal)
_BLOCKED_NAMES = {"open", "exec", "eval", "compile", "__import__", "input", "breakpoint", "help", "globals", "locals", "vars", "dir"}
_ALLOWED_BUILTINS = {
    "abs": abs, "all": all, "any": any, "bool": bool, "dict": dict, "enumerate": enumerate,
    "float": float, "int": int, "len": len, "list": list, "max": max, "min": min,
    "range": range, "reversed": reversed, "round": round, "set": set, "sorted": sorted,
    "str": str, "sum": sum, "tuple": tuple, "zip": zip,
}


def validate(code: str, sandbox: bool) -> None:
    if not sandbox:
        return
    tree = ast.parse(code, mode="exec")
    for node in ast.walk(tree):
        if isinstance(node, _BLOCKED_NODES):
            raise PermissionError(f"Sandbox blocks {type(node).__name__}")
        if isinstance(node, ast.Name) and node.id in _BLOCKED_NAMES:
            raise PermissionError(f"Sandbox blocks {node.id}")
        if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            raise PermissionError("Sandbox blocks private attributes")


def main() -> None:
    request = json.loads(sys.stdin.read())
    code = str(request.get("code", ""))
    sandbox = bool(request.get("sandbox", True))
    validate(code, sandbox)
    scope: dict[str, Any] = {
        "variables": request.get("variables", {}),
        "result": None,
        "math": math,
        "re": re,
        "statistics": statistics,
    }
    builtins = _ALLOWED_BUILTINS if sandbox else __builtins__
    exec(compile(code, "<workflow-script>", "exec"), {"__builtins__": builtins}, scope)
    print(json.dumps({"result": scope.get("result"), "variables": scope.get("variables")}, ensure_ascii=False, default=str))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"error": str(exc), "errorType": type(exc).__name__}, ensure_ascii=False))
        raise SystemExit(1)
