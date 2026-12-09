from __future__ import annotations

import ast
import base64
import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlparse

_PATTERN = re.compile(r"{{\s*([^{}]+?)\s*}}")


def _get_path(data: Any, path: str, default: Any = None) -> Any:
    current = data
    for token in re.findall(r"[^.\[\]]+", path):
        try:
            if isinstance(current, dict):
                current = current.get(token, default)
            elif isinstance(current, (list, tuple)):
                index = int(token)
                current = current[index] if -len(current) <= index < len(current) else default
            else:
                current = getattr(current, token, default)
        except (ValueError, TypeError, IndexError, KeyError):
            return default
        if current is default:
            return default
    return current


def interpolate(value: Any, variables: dict[str, Any]) -> Any:
    if isinstance(value, dict):
        return {k: interpolate(v, variables) for k, v in value.items()}
    if isinstance(value, list):
        return [interpolate(v, variables) for v in value]
    if not isinstance(value, str):
        return value
    full = _PATTERN.fullmatch(value)
    if full:
        return _get_path(variables, full.group(1), "")
    return _PATTERN.sub(lambda m: str(_get_path(variables, m.group(1), "")), value)


def default(value: Any, fallback: Any = None) -> Any:
    return fallback if value is None or value == "" else value


def date_format(value: Any = None, fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    if value in (None, "", "now"):
        dt = datetime.now(timezone.utc)
    elif isinstance(value, (int, float)):
        dt = datetime.fromtimestamp(value, tz=timezone.utc)
    else:
        text = str(value).replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
    return dt.strftime(fmt)


def url_parse(value: str) -> dict[str, Any]:
    p = urlparse(value)
    return {"scheme": p.scheme, "host": p.hostname, "port": p.port, "path": p.path, "query": parse_qs(p.query), "fragment": p.fragment}


def b64encode(value: Any) -> str:
    raw = value if isinstance(value, bytes) else str(value).encode("utf-8")
    return base64.b64encode(raw).decode("ascii")


def b64decode(value: str) -> str:
    return base64.b64decode(value).decode("utf-8")


def md5(value: Any) -> str:
    return hashlib.md5(str(value).encode("utf-8"), usedforsecurity=False).hexdigest()


def json_parse(value: str, fallback: Any = None) -> Any:
    try:
        return json.loads(value)
    except Exception:
        return fallback


def regex_extract(pattern: str, value: str, group: int | str = 0, fallback: Any = None) -> Any:
    m = re.search(pattern, value)
    if not m:
        return fallback
    try:
        return m.group(group)
    except (IndexError, KeyError):
        return fallback


def substring(value: Any, start: int = 0, end: int | None = None) -> str:
    return str(value)[start:end]


_ALLOWED_FUNCS = {
    "default": default,
    "date_format": date_format,
    "url_parse": url_parse,
    "url_encode": quote,
    "url_decode": unquote,
    "b64encode": b64encode,
    "b64decode": b64decode,
    "md5": md5,
    "json_parse": json_parse,
    "regex_extract": regex_extract,
    "substring": substring,
    "len": len,
    "str": str,
    "int": int,
    "float": float,
    "bool": bool,
    "min": min,
    "max": max,
    "sum": sum,
    "round": round,
    "sorted": sorted,
    "abs": abs,
}
_ALLOWED_NODES = (
    ast.Expression, ast.BoolOp, ast.BinOp, ast.UnaryOp, ast.Compare, ast.Name, ast.Load,
    ast.Constant, ast.List, ast.Tuple, ast.Dict, ast.Set, ast.Subscript, ast.Slice,
    ast.And, ast.Or, ast.Not, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv,
    ast.Mod, ast.Pow, ast.USub, ast.UAdd, ast.Eq, ast.NotEq, ast.Lt, ast.LtE,
    ast.Gt, ast.GtE, ast.In, ast.NotIn, ast.Is, ast.IsNot, ast.Call, ast.IfExp,
)


def safe_eval(expression: str, variables: dict[str, Any], fallback: Any = None, strict: bool = False) -> Any:
    try:
        tree = ast.parse(expression, mode="eval")
        for node in ast.walk(tree):
            if not isinstance(node, _ALLOWED_NODES):
                raise ValueError(f"Expression construct not allowed: {type(node).__name__}")
            if isinstance(node, ast.Call):
                if not isinstance(node.func, ast.Name) or node.func.id not in _ALLOWED_FUNCS:
                    raise ValueError("Function is not allowed")
            if isinstance(node, ast.Name) and node.id.startswith("__"):
                raise ValueError("Private names are not allowed")
        return eval(compile(tree, "<expression>", "eval"), {"__builtins__": {}}, {**_ALLOWED_FUNCS, **variables})
    except Exception:
        if strict:
            raise
        return fallback


def check_breakpoint(rule: Any, variables: dict[str, Any]) -> bool:
    if not rule or not getattr(rule, "enabled", False):
        return False
    operator = getattr(rule, "operator", "equals")
    if operator == "expression":
        return bool(safe_eval(getattr(rule, "expression", "False") or "False", variables, False))
    current = _get_path(variables, getattr(rule, "variable", ""), None)
    expected = getattr(rule, "value", None)
    if operator == "truthy": return bool(current)
    if operator == "equals": return current == expected
    if operator == "contains": return str(expected) in current if isinstance(current, (str, list, tuple, dict)) else False
    try:
        if operator == "gt": return current > expected
        if operator == "gte": return current >= expected
        if operator == "lt": return current < expected
        if operator == "lte": return current <= expected
    except TypeError:
        return False
    return False
