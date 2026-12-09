from __future__ import annotations

import asyncio
import csv
import json
import os
import random
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import pyperclip

from .errors import NodeExecutionError
from .expression import interpolate, safe_eval


@dataclass
class Result:
    success: bool = True
    route: str = "success"
    outputs: dict[str, Any] = field(default_factory=dict)
    message: str | None = None


@dataclass
class Context:
    variables: dict[str, Any]
    clients: Any
    runtime: Any

    def previous_outputs(self) -> dict[str, Any]:
        """
        返回当前已执行节点的 outputs 合并字典。
        仅用于 scroll_wheel 等节点回溯前一个视觉/OCR节点的屏幕坐标。
        """
        merged: dict[str, Any] = {}
        history = getattr(self.runtime, "_output_history", []) if self.runtime else []
        # history 里按执行顺序（先→后），倒序遍历以便最近的覆盖旧的（我们要最新的）
        for item in reversed(history):
            if isinstance(item, dict):
                for k, v in (item.get("outputs") or {}).items():
                    if k not in merged:
                        merged[k] = v
        # 兜底：直接用 variables 中存储的上一步输出（很多节点会存变量）
        for k, v in (self.variables or {}).items():
            if k not in merged:
                merged[k] = v
        return merged

    def last_output_with(self, key: str) -> Any:
        for item in reversed(getattr(self.runtime, "_output_history", []) or []):
            if isinstance(item, dict):
                for k, v in (item.get("outputs") or {}).items():
                    if isinstance(v, dict) and key in v:
                        return v
        for v in (self.variables or {}).values():
            if isinstance(v, dict) and key in v:
                return v
        return None


def _output(cfg: dict[str, Any], context: Context, value: Any, default_name: str) -> Result:
    name = str(cfg.get("outputVariable", default_name))
    context.variables[name] = value
    return Result(outputs={name: value})


async def _behavior_delay(cfg: dict[str, Any], context: Context, key: str = "preActionDelay") -> int:
    value = cfg.get(key)
    if not value:
        return 0
    if isinstance(value, str):
        profiles = getattr(context.runtime.workflow, "metadata", {}).get("behaviorProfiles", {})
        value = profiles.get(value, {})
    if not isinstance(value, dict) or not value.get("enabled", True):
        return 0
    minimum = int(interpolate(value.get("minMs", 0), context.variables) or 0)
    maximum = int(interpolate(value.get("maxMs", minimum), context.variables) or minimum)
    actual = random.randint(min(minimum, maximum), max(minimum, maximum))
    if actual > 0 and not context.runtime.workflow.config.ignoreAllDelays:
        await asyncio.sleep(actual / 1000)
    await context.runtime.log("debug", f"前置随机延时 {actual}ms，区间 [{minimum}, {maximum}]", None)
    return actual


class Start:
    async def execute(self, n, c): return Result()


class Log:
    async def execute(self, n, c):
        message = str(interpolate(n.config.get("message", ""), c.variables))
        await c.runtime.log(str(n.config.get("level", "info")), message, n.id)
        return Result(message=message)


class Delay:
    async def execute(self, n, c):
        cfg = interpolate(n.config, c.variables)
        mode = cfg.get("mode", "fixed")
        if mode == "random":
            minimum = max(0, int(cfg.get("minMilliseconds", cfg.get("minMs", 0)) or 0))
            maximum = max(0, int(cfg.get("maxMilliseconds", cfg.get("maxMs", minimum)) or minimum))
            actual = random.randint(min(minimum, maximum), max(minimum, maximum))
            message = f"随机延时实际 {actual}ms，区间 [{minimum}, {maximum}]"
        else:
            actual = max(0, int(cfg.get("milliseconds", 1000) or 0))
            message = f"固定延时 {actual}ms"
        if c.runtime.workflow.config.ignoreAllDelays:
            await c.runtime.log("debug", message + "；调试开关已忽略", n.id)
            return Result(outputs={"actualDelayMs": 0})
        await c.runtime.log("debug", message, n.id)
        await asyncio.sleep(actual / 1000)
        return Result(outputs={"actualDelayMs": actual})


class SetVariable:
    async def execute(self, n, c):
        name = n.config["name"]
        value = interpolate(n.config.get("value"), c.variables)
        declared = n.config.get("valueType") or c.runtime.workflow.variableTypes.get(name)
        if declared:
            converters = {"string": str, "number": float, "integer": int, "boolean": bool, "array": list, "dictionary": dict}
            if declared in converters and value is not None:
                try: value = converters[declared](value)
                except Exception as exc: raise ValueError(f"Cannot convert {name} to {declared}: {exc}") from exc
        c.variables[name] = value
        return Result(outputs={name: value})


class Condition:
    async def execute(self, n, c):
        expression = str(interpolate(n.config.get("expression", "False"), c.variables))
        ok = bool(safe_eval(expression, c.variables, n.config.get("defaultValue", False), bool(n.config.get("strict", False))))
        return Result(route="true" if ok else "false", outputs={str(n.config.get("outputVariable", "condition")): ok})


class Loop:
    async def execute(self, n, c):
        key = "__loop_" + n.id
        state = c.variables.setdefault(key, {"index": 0})
        mode = n.config.get("mode", "count")
        if mode == "infinite":
            go = True
        elif mode == "while":
            go = bool(safe_eval(str(interpolate(n.config.get("expression", "False"), c.variables)), c.variables, False))
        elif mode == "random_count":
            # 首次进入时随机生成目标次数，后续循环复用
            if "target" not in state:
                import random
                lo = int(interpolate(n.config.get("minCount", 2), c.variables) or 2)
                hi = int(interpolate(n.config.get("maxCount", 8), c.variables) or 8)
                if lo > hi:
                    lo, hi = hi, lo
                state["target"] = random.randint(lo, hi)
            go = state["index"] < state["target"]
        else:
            go = state["index"] < int(interpolate(n.config.get("count", 1), c.variables) or 0)
        if go:
            index = state["index"]
            state["index"] += 1
            name = n.config.get("indexVariable", "loopIndex")
            c.variables[name] = index
            return Result(route="body", outputs={name: index})
        c.variables.pop(key, None)
        return Result(route="done")


class ForEach:
    async def execute(self, n, c):
        key = "__foreach_" + n.id
        state = c.variables.get(key)
        if state is None:
            items = interpolate(n.config.get("items", []), c.variables)
            if isinstance(items, str): items = c.variables.get(items, [])
            if isinstance(items, dict): items = [{"key": k, "value": v} for k, v in items.items()]
            if not isinstance(items, list): raise ValueError("foreach items must be list or dictionary")
            state = {"index": 0, "items": items}
            c.variables[key] = state
        if state["index"] < len(state["items"]):
            index = state["index"]
            item = state["items"][index]
            state["index"] += 1
            item_name = n.config.get("itemVariable", "item")
            index_name = n.config.get("indexVariable", "itemIndex")
            c.variables[item_name] = item
            c.variables[index_name] = index
            return Result(route="body", outputs={item_name: item, index_name: index})
        c.variables.pop(key, None)
        return Result(route="done")


class CsvLoad:
    async def execute(self, n, c):
        cfg = interpolate(n.config, c.variables)
        path = Path(str(cfg["path"])).expanduser()
        with path.open(encoding=cfg.get("encoding", "utf-8-sig"), newline="") as file:
            rows = list(csv.DictReader(file))
        return _output(cfg, c, rows, "csvRows")


class HttpRequest:
    async def execute(self, n, c):
        cfg = interpolate(n.config, c.variables)
        async with httpx.AsyncClient(timeout=float(cfg.get("timeoutSeconds", 30))) as client:
            response = await client.request(cfg.get("method", "GET"), cfg["url"], headers=cfg.get("headers"), params=cfg.get("params"), json=cfg.get("json"), content=cfg.get("body"))
        out = {"status": response.status_code, "headers": dict(response.headers), "text": response.text}
        try: out["json"] = response.json()
        except Exception: out["json"] = None
        if cfg.get("raiseForStatus", True): response.raise_for_status()
        return _output(cfg, c, out, "httpResponse")


class FileRead:
    async def execute(self, n, c):
        cfg = interpolate(n.config, c.variables)
        value = Path(cfg["path"]).expanduser().read_text(encoding=cfg.get("encoding", "utf-8"))
        if cfg.get("format") == "json": value = json.loads(value)
        return _output(cfg, c, value, "fileContent")


class FileWrite:
    async def execute(self, n, c):
        cfg = interpolate(n.config, c.variables)
        path = Path(cfg["path"]).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        value = cfg.get("content", "")
        value = json.dumps(value, ensure_ascii=False, indent=2) if cfg.get("format") == "json" else str(value)
        with path.open("a" if cfg.get("append") else "w", encoding=cfg.get("encoding", "utf-8")) as file: file.write(value)
        return Result(outputs={"path": str(path)})


class Clipboard:
    async def execute(self, n, c):
        if n.config.get("action", "read") == "write":
            value = str(interpolate(n.config.get("value", ""), c.variables))
            pyperclip.copy(value)
            return Result(outputs={"clipboard": value})
        return _output(n.config, c, pyperclip.paste(), "clipboard")


class PythonScript:
    async def execute(self, n, c):
        cfg = interpolate(n.config, c.variables)
        sandbox = bool(cfg.get("sandbox", True))
        if not sandbox and not cfg.get("allowUnsafe", False):
            raise NodeExecutionError("Unsafe Python script requires allowUnsafe=true", error_type="security_violation", retryable=False)
        request = json.dumps({"code": cfg.get("code", ""), "variables": c.variables, "sandbox": sandbox}, ensure_ascii=False)
        runner = Path(__file__).with_name("sandbox_runner.py")
        process = await asyncio.create_subprocess_exec(sys.executable, "-I", str(runner), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, env={"PYTHONIOENCODING": "utf-8"})
        timeout = max(0.1, int(cfg.get("scriptTimeoutMs", 5000)) / 1000)
        try:
            stdout, stderr = await asyncio.wait_for(process.communicate(request.encode("utf-8")), timeout)
        except asyncio.TimeoutError:
            process.kill(); await process.wait()
            raise NodeExecutionError("Python script timed out and was terminated", error_type="script_timeout", retryable=False)
        if process.returncode:
            try: detail = json.loads(stdout.decode("utf-8") or "{}").get("error")
            except Exception: detail = stderr.decode("utf-8", errors="replace")
            raise NodeExecutionError("Python script failed: " + str(detail), error_type="script_error", retryable=False)
        data = json.loads(stdout.decode("utf-8"))
        if cfg.get("mergeVariables", True) and isinstance(data.get("variables"), dict): c.variables.update(data["variables"])
        return _output(cfg, c, data.get("result"), "scriptResult")


class JsScript:
    async def execute(self, n, c):
        cfg = interpolate(n.config, c.variables)
        payload = {"code": cfg.get("code", ""), "argument": cfg.get("argument"), "sandbox": bool(cfg.get("sandbox", True)), "timeoutMs": int(cfg.get("scriptTimeoutMs", 5000))}
        data = await c.clients.browser("/page/evaluate", payload)
        value = data.get("result") if isinstance(data, dict) else data
        return _output(cfg, c, value, "scriptResult")


def _resolve_click_screen_xy(cfg: dict[str, Any], c: "Context") -> tuple[int | None, int | None]:
    """
    system 模式下 click/hover/drag/double_click 等动作寻找屏幕坐标落点：
    1. 显式 clickAtX/clickAtY 直接用（最高优先级）
    2. cfg.screenX/screenY（某些节点 config 内直接带的）
    3. last_output_with("screenX")：找前一个视觉/ocr/dom节点输出的 screenX/screenY（最准）
    4. c.variables 中所有 dict 值中找有 screenX/screenY 的（兜底扫一遍）
    返回 (x,y) 或 (None,None)
    """
    if isinstance(cfg.get("clickAtX"), int) and isinstance(cfg.get("clickAtY"), int):
        return int(cfg["clickAtX"]), int(cfg["clickAtY"])
    if isinstance(cfg.get("screenX"), int) and isinstance(cfg.get("screenY"), int):
        return int(cfg["screenX"]), int(cfg["screenY"])
    last = c.last_output_with("screenX") if hasattr(c, "last_output_with") else None
    if last and isinstance(last.get("screenX"), int) and isinstance(last.get("screenY"), int):
        return int(last["screenX"]), int(last["screenY"])
    for _, v in (c.variables or {}).items():
        if isinstance(v, dict) and isinstance(v.get("screenX"), int) and isinstance(v.get("screenY"), int):
            return int(v["screenX"]), int(v["screenY"])
    return None, None


class BrowserAction:
    ROUTES = {"start": "/browser/start", "close": "/browser/close", "navigate": "/page/navigate", "click": "/dom/click", "double_click": "/dom/double-click", "middle_click": "/dom/click", "input": "/dom/input", "extract_text": "/dom/text", "wait": "/dom/wait", "js": "/page/evaluate", "scroll": "/page/scroll", "scroll_wheel": "/page/scroll", "screenshot": "/page/screenshot", "hover": "/dom/hover", "drag": "/dom/drag", "wait_response": "/network/wait-response", "auto_close_popups": "/page/auto-close-popups", "load_environment": "/environment/load"}
    _NEEDS_SESSION = {"navigate", "click", "double_click", "middle_click", "input", "extract_text", "wait", "js", "scroll", "scroll_wheel", "screenshot", "hover", "drag", "wait_response", "auto_close_popups", "load_environment"}
    # ⚠️ interactionMode=system 的动作：直接调用 vision-service，完全不依赖 browser-service（因此也不进 _NEEDS_SESSION 检查）
    # 否则即便是 system scroll_wheel，也会先访问 /health → 8767挂了就抛 network_timeout，system分支根本跑不到
    _SYSTEM_ACTIONS = {"click", "double_click", "middle_click", "input", "hover", "drag", "scroll_wheel"}

    async def execute(self, n, c):
        cfg = interpolate(n.config, c.variables)
        action = cfg.get("action")
        if action not in self.ROUTES: raise ValueError("Unsupported browser action: " + str(action))
        mode = cfg.get("interactionMode", "dom")
        # ⚠️ system 模式的动作完全走 vision-service（系统鼠标/键盘 API），不依赖 Chrome 浏览器
        # 必须放在 _NEEDS_SESSION / health 检查之前，否则 browser-service 挂了 system 也跑不起来
        if mode == "system" and action in self._SYSTEM_ACTIONS:
            await _behavior_delay(cfg, c)
            if action == "scroll_wheel":
                # 系统鼠标滚轮 + 鼠标移动到目标位置（4级策略）
                scroll_dx = int(cfg.get("wheelDeltaX", 0))
                scroll_dy = int(cfg.get("wheelDeltaY", 3))
                scroll_curve = cfg.get("mouseCurve", True)
                cursor_mode = str(cfg.get("mouseCursorPosition") or "window_center").lower()
                sx, sy = None, None
                if cursor_mode == "none":
                    sx, sy = None, None
                elif isinstance(cfg.get("scrollAtX"), int) and isinstance(cfg.get("scrollAtY"), int):
                    sx, sy = int(cfg["scrollAtX"]), int(cfg["scrollAtY"])
                elif cursor_mode in ("previous_result", "auto", "window_center"):
                    last_loc = None
                    if cursor_mode != "window_center":
                        last_loc = c.last_output_with("screenX") if hasattr(c, "last_output_with") else None
                    if not last_loc:
                        for _, v in (c.variables or {}).items():
                            if isinstance(v, dict) and isinstance(v.get("screenX"), int) and isinstance(v.get("screenY"), int):
                                last_loc = v
                                break
                    if last_loc and cursor_mode != "window_center":
                        sx = int(last_loc["screenX"] + int(cfg.get("clickOffsetX", 0)))
                        sy = int(last_loc["screenY"] + int(cfg.get("clickOffsetY", 0)))
                    else:
                        win_cfg = cfg.get("window") or {}
                        try:
                            r = await c.clients.vision("/window/rect", {
                                "title": win_cfg.get("title"), "handle": win_cfg.get("handle")
                            })
                            if r and int((r or {}).get("width", 0) or 0) > 0:
                                sx = int(r["left"] + r["width"] / 2 + int(cfg.get("clickOffsetX", 0)))
                                sy = int(r["top"] + r["height"] / 2 + int(cfg.get("clickOffsetY", 0)))
                        except Exception:
                            pass
                await c.clients.vision("/input/scroll", {
                    "deltaX": scroll_dx, "deltaY": scroll_dy,
                    "x": sx, "y": sy, "curve": scroll_curve,
                })
                data = {"deltaX": scroll_dx, "deltaY": scroll_dy, "cursorX": sx, "cursorY": sy,
                        "cursorMoved": sx is not None and sy is not None, "cursorMode": cursor_mode}
            elif action == "click":
                sx, sy = _resolve_click_screen_xy(cfg, c)
                if sx is None or sy is None: raise NodeExecutionError("system click requires previous screenX/screenY output", error_type="config_error", retryable=False)
                off_x = int(cfg.get("clickOffsetX", 0))
                off_y = int(cfg.get("clickOffsetY", 0))
                btns = {"left": "primary", "right": "secondary", "middle": "middle"}
                btn = btns.get(str(cfg.get("mouseButton") or "left"), "primary")
                await c.clients.vision("/input/click", {"x": sx + off_x, "y": sy + off_y, "button": btn, "curve": cfg.get("mouseCurve", True)})
                data = {"x": sx + off_x, "y": sy + off_y, "button": btn}
            elif action == "double_click":
                sx, sy = _resolve_click_screen_xy(cfg, c)
                if sx is None or sy is None: raise NodeExecutionError("system double_click requires previous screenX/screenY output", error_type="config_error", retryable=False)
                await c.clients.vision("/input/click", {"x": sx, "y": sy, "button": "primary", "count": 2, "curve": cfg.get("mouseCurve", True)})
                data = {"x": sx, "y": sy, "button": "primary", "count": 2}
            elif action == "middle_click":
                sx, sy = _resolve_click_screen_xy(cfg, c)
                if sx is None or sy is None: raise NodeExecutionError("system middle_click requires previous screenX/screenY output", error_type="config_error", retryable=False)
                await c.clients.vision("/input/click", {"x": sx, "y": sy, "button": "middle", "curve": cfg.get("mouseCurve", True)})
                data = {"x": sx, "y": sy, "button": "middle"}
            elif action == "hover":
                sx, sy = _resolve_click_screen_xy(cfg, c)
                if sx is None or sy is None: raise NodeExecutionError("system hover requires previous screenX/screenY output", error_type="config_error", retryable=False)
                t = int(cfg.get("durationMs", 800))
                await c.clients.vision("/input/hover", {"x": sx, "y": sy, "durationMs": t})
                data = {"x": sx, "y": sy, "durationMs": t}
            elif action == "drag":
                sx, sy = _resolve_click_screen_xy(cfg, c)
                if sx is None or sy is None: raise NodeExecutionError("system drag requires previous screenX/screenY output", error_type="config_error", retryable=False)
                ex = int(cfg.get("endX", sx + int(cfg.get("dragOffsetX", 200))))
                ey = int(cfg.get("endY", sy + int(cfg.get("dragOffsetY", 0))))
                if cfg.get("dragOffsetX") or cfg.get("dragOffsetY"):
                    ex, ey = sx + int(cfg.get("dragOffsetX", 0)), sy + int(cfg.get("dragOffsetY", 0))
                dur = int(cfg.get("dragDurationMs", 600))
                btn = "primary" if str(cfg.get("mouseButton") or "left") == "left" else "secondary"
                await c.clients.vision("/input/drag", {"fromX": sx, "fromY": sy, "toX": ex, "toY": ey, "button": btn, "durationMs": dur})
                data = {"fromX": sx, "fromY": sy, "toX": ex, "toY": ey, "durationMs": dur, "button": btn}
            elif action == "input":
                text = str(cfg.get("text") or cfg.get("value") or "")
                if not text:
                    data = {"typed": False, "reason": "text/value is empty"}
                else:
                    try:
                        await c.clients.vision("/input/type", {"text": text, "keyDelayMs": int(cfg.get("keyDelayMs", 30))})
                        data = {"typed": True, "chars": len(text)}
                    except Exception as ex:
                        data = {"typed": False, "error": str(ex)}
            else:
                raise NodeExecutionError(f"system mode not implemented for action {action}", error_type="config_error", retryable=False)
            return _output(cfg, c, data, cfg.get("outputVariable") or "actionOutput")
        # ⚠️ 以下为 DOM 模式（依赖 browser-service） — 才需要 health / session 检查
        if action in self._NEEDS_SESSION:
            health = await c.clients.browser("/health", method="GET")
            if not health or not health.get("started"):
                await c.clients.browser("/browser/start", {})
        await _behavior_delay(cfg, c)
        if action in {"scroll", "scroll_wheel"}:
            direction = cfg.get("scrollDirection", "down")
            amount = int(cfg.get("scrollAmount", 600))
            dx = int(cfg.get("deltaX", 0))
            dy = int(cfg.get("deltaY", 0))
            if direction == "down": dy = dy or amount
            elif direction == "up": dy = dy or -amount
            elif direction == "left": dx = dx or -amount
            elif direction == "right": dx = dx or amount
            cfg = {**cfg, "deltaX": dx, "deltaY": dy}
        # ⚠️ DOM 模式：所有动作交给 browser-service（包括 scroll_wheel 在 DOM 模式下走 /page/scroll）
        # interactionMode=system 的分支在 L284-L374 已提前 return，这里不需要再判断 mode
        data = await c.clients.browser(self.ROUTES[action], cfg)
        return _output(cfg, c, data, "browserResult")


class VisionAction:
    async def _resolve_roi(self, cfg: dict[str, Any], c: Context) -> dict[str, Any]:
        mode = cfg.get("roiMode", "window")
        if cfg.get("globalSearch") or mode == "global": return {"globalSearch": True}
        roi = dict(cfg.get("roi") or {})
        if mode == "screen":
            return {"roiMode": "screen", "roi": roi, "globalSearch": False}
        if mode == "dom_anchor":
            anchor = cfg.get("domAnchor") or {}
            rect = await c.clients.browser("/dom/screen-rect", anchor)
            return {"roiMode": "screen", "roi": {"x": int(rect["x"] + roi.get("relative_rx", roi.get("x", 0))), "y": int(rect["y"] + roi.get("relative_ry", roi.get("y", 0))), "width": int(roi.get("width", rect["width"])), "height": int(roi.get("height", rect["height"]))}, "globalSearch": False}
        return {"roiMode": "window", "roi": roi, "window": cfg.get("window", {}), "globalSearch": False}

    async def _perform_action(self, cfg: dict[str, Any], data: dict[str, Any], c: Context) -> None:
        action = cfg.get("action", "click")
        if action in {"none", "locate", "extract"}: return
        await _behavior_delay(cfg, c)
        x = int(data["screenX"]) + int(cfg.get("clickOffsetX", 0))
        y = int(data["screenY"]) + int(cfg.get("clickOffsetY", 0))
        common = {"x": x, "y": y, "curve": cfg.get("mouseCurve", True), "randomDelay": cfg.get("randomDelay", True), "pressDurationMinMs": cfg.get("pressDurationMinMs", 35), "pressDurationMaxMs": cfg.get("pressDurationMaxMs", 130)}
        if action == "click": await c.clients.vision("/input/click", common)
        elif action == "hover": await c.clients.vision("/input/hover", {**common, "durationMs": cfg.get("hoverDurationMs", 500)})
        elif action in {"drag", "slider"}:
            await c.clients.vision("/input/drag", {**common, "endX": int(cfg.get("endX", x + int(cfg.get("deltaX", 100)))), "endY": int(cfg.get("endY", y + int(cfg.get("deltaY", 0)))), "durationMs": cfg.get("dragDurationMs", 800)})
        else: raise ValueError("Unsupported vision action: " + str(action))

    async def execute(self, n, c):
        cfg = interpolate(n.config, c.variables)
        strategies = cfg.get("strategies")
        if not strategies:
            order = (["dom"] if cfg.get("dom") else []) + list(cfg.get("visionOrder") or c.runtime.workflow.config.defaultVisionOrder)
            strategies = [{"type": strategy, "enabled": True} for strategy in order]
        errors: list[str] = []
        common_roi = await self._resolve_roi(cfg, c)
        last_region: dict[str, Any] | None = None
        outputs: dict[str, Any] = {}
        for strategy_spec in strategies:
            if not strategy_spec.get("enabled", True): continue
            strategy = strategy_spec.get("type")
            started = time.perf_counter()
            success = False
            try:
                if strategy == "dom":
                    dom = {**(cfg.get("dom") or {}), **strategy_spec.get("params", {})}
                    if not dom.get("selector"): raise NodeExecutionError("DOM selector is empty", error_type="target_not_found", retryable=False)
                    action = cfg.get("action", "click")
                    selector = dom.get("selector", "")
                    timeout_ms = dom.get("timeoutMs", 10000)
                    await c.runtime.log("info", f"[DOM] 选择器={selector}, 动作={action}, 超时={timeout_ms}ms", n.id)
                    if action not in {"none", "locate", "extract"}:
                        await _behavior_delay(cfg, c)
                    if action == "hover": data = await c.clients.browser("/dom/hover", dom)
                    elif action in {"drag", "slider"}: data = await c.clients.browser("/dom/drag", {**dom, "targetSelector": cfg.get("targetSelector"), "targetIndex": cfg.get("targetIndex", 0)})
                    else: data = await c.clients.browser("/dom/action", {**dom, "action": action if action in {"click", "double_click", "input", "extract_text"} else "locate"})
                    elapsed_ms = int((time.perf_counter() - started) * 1000)
                    if action in {"locate", "click", "double_click"} and data:
                        bb = data.get("boundingBox") or (data.get("data") or {}).get("boundingBox") if isinstance(data, dict) else None
                        count = data.get("count") or (data.get("data") or {}).get("count") if isinstance(data, dict) else None
                        await c.runtime.log("info", f"[DOM] ✅ 成功: 选择器={selector}, 位置={bb}, 元素数={count}, 耗时={elapsed_ms}ms", n.id)
                    elif action == "extract_text":
                        text = data.get("text") if isinstance(data, dict) else None
                        await c.runtime.log("info", f"[DOM] ✅ 提取文本: '{text}', 耗时={elapsed_ms}ms", n.id)
                    else:
                        await c.runtime.log("info", f"[DOM] ✅ 成功: {action}, 耗时={elapsed_ms}ms", n.id)
                    result = {"strategy": "dom", "result": data}
                elif strategy in {"ocr", "orb"}:
                    params_key = "ocrParam" if strategy == "ocr" else "orbParam"
                    params = {**(cfg.get(params_key) or {}), **strategy_spec.get("params", {})}
                    if strategy == "orb" and not params.get("templateBase64") and params.get("assetId"):
                        params["templateBase64"] = c.runtime.asset_store.resolve_base64(params["assetId"])
                    region = common_roi
                    if strategy_spec.get("usePreviousMatchAsRoi") and last_region:
                        region = {"roiMode": "screen", "roi": last_region, "globalSearch": False}
                    payload = {**region, "excludeRois": cfg.get("excludeRois", []), "preprocess": cfg.get("preprocess", {}), "sortStrategy": strategy_spec.get("sortStrategy", cfg.get("sortStrategy", "top_down")), "annotate": bool(cfg.get("annotate", False)), "adaptive": bool(cfg.get("adaptiveVision", True)), **params}
                    if strategy == "ocr":
                        target = params.get("targetText", "")
                        mode = params.get("matchMode", "contains")
                        lang = params.get("language", "ch")
                        min_conf = params.get("minConfidence", 0.0)
                        roi_info = (f"ROI={region.get('roi')}" if region.get("roi") else "全局搜索") if not region.get("globalSearch") else "全局搜索"
                        await c.runtime.log("info", f"[OCR] 🔍 开始识别: 目标文字='{target}', 模式={mode}, 语言={lang}, 最低置信度={min_conf}, {roi_info}", n.id)
                        # OCR 前置健康检查：确认 vision-service 的 OCR 引擎是否就绪，失败时直接给出可操作的错误
                        # （避免用户直到 /ocr/scan 返回 503 才知道是 Lite 版 / 模型缺失）
                        try:
                            h = await c.clients.vision("/health", method="GET")
                            detail = (h or {}).get("ocrDetail") or {}
                            avail = (h or {}).get("ocrAvailable", False)
                            ocr_err = (h or {}).get("ocrInitError") or detail.get("initError") or ""
                            if not avail or ocr_err:
                                missing = ""
                                ms = detail.get("missingSubdirs") or {}
                                if ms.get("ch"):
                                    missing = f"；缺失ch模型子目录: {','.join(ms['ch'])}"
                                await c.runtime.log(
                                    "warning",
                                    f"[OCR] ⚠️ vision-service 报告 OCR 不可用: {ocr_err}{missing}",
                                    n.id,
                                )
                        except Exception as _h_err:
                            await c.runtime.log(
                                "warning",
                                f"[OCR] ⚠️ vision-service /health 检查失败（不影响继续尝试识别）: {_h_err}",
                                n.id,
                            )
                    if strategy == "orb":
                        asset_id = params.get("assetId", "N/A")
                        thresh = params.get("threshold", 0.7)
                        min_matches = params.get("minMatches", 8)
                        max_feat = params.get("maxFeature", 800)
                        scales = params.get("scales", [1.0])
                        adaptive = params.get("adaptive", cfg.get("adaptiveVision", True))
                        await c.runtime.log(
                            "info",
                            f"[ORB] 🔍 开始匹配: assetId={asset_id}, threshold={thresh}, minMatches={min_matches}, maxFeature={max_feat}, adaptive={adaptive}, scales={scales}",
                            n.id,
                        )
                        # ORB 前置检查：验证 vision-service 是否在线（不验证 OCR 模型，ORB 不依赖 PaddleOCR）
                        try:
                            _h = await c.clients.vision("/health", method="GET")
                            if not _h:
                                await c.runtime.log("warning", "[ORB] ⚠️ vision-service /health 返回空，服务可能未就绪", n.id)
                        except Exception as _h_err:
                            await c.runtime.log("warning", f"[ORB] ⚠️ vision-service /health 检查失败（不影响继续尝试匹配）: {_h_err}", n.id)
                    try:
                        data = await c.clients.vision("/ocr/scan" if strategy == "ocr" else "/orb/match", payload)
                    except Exception as scan_exc:
                        elapsed_ms = int((time.perf_counter() - started) * 1000)
                        msg = str(scan_exc)
                        # 如果是 503 / 500 HTTP 错误，vision-service 一般把详情放在 response JSON 的 msg 里，
                        # 这里尽量把关键信息展开给排障日志
                        try:
                            import aiohttp  # 延迟 import, 避免非 HTTP 客户端出问题
                            if isinstance(scan_exc, aiohttp.ClientResponseError):
                                try:
                                    txt = scan_exc.message
                                    msg = f"HTTP {scan_exc.status}: {txt}"
                                except Exception:
                                    msg = f"HTTP {scan_exc.status}: {scan_exc}"
                        except Exception:
                            pass
                        await c.runtime.log("error", f"[{strategy.upper()}] ❌ 接口异常: {msg}, 耗时={elapsed_ms}ms", n.id, error=str(scan_exc))
                        raise NodeExecutionError(msg, error_type="vision_service_error", retryable=True) from scan_exc
                    elapsed_ms = int((time.perf_counter() - started) * 1000)
                    if strategy == "ocr":
                        target = params.get("targetText", "")
                        mode = params.get("matchMode", "contains")
                        candidates = data.get("candidates", []) if isinstance(data, dict) else []
                        matched = data.get("matched", False) if isinstance(data, dict) else False
                        # OCR 返回的诊断截图路径和更详细的 reason，全部尽量落日志，方便用户排查
                        dbg = (data or {}).get("debugScreenshot") or ""
                        stage = (data or {}).get("diagnoseStage") or ""
                        if matched:
                            recog_text = data.get("text", "")
                            orig_text = data.get("originalText", "")
                            score = data.get("score", 0)
                            sel_idx = data.get("selectedIndex", 0)
                            center = (data.get("centerX"), data.get("centerY"))
                            text_diff = f", 原始='{orig_text}'" if orig_text and orig_text != recog_text else ""
                            await c.runtime.log("info", (
                                f"[OCR] ✅ 匹配成功: 目标='{target}'({mode}) -> 识别='{recog_text}'{text_diff}, "
                                f"置信度={score:.3f}, 第{sel_idx}个/共{len(candidates)}个匹配, "
                                f"位置中心={center}, 耗时={elapsed_ms}ms"
                            ), n.id)
                        else:
                            all_texts = [f"'{c.get('text','')}'({c.get('score',0):.2f})" for c in candidates] if candidates else []
                            recog_list = ", ".join(all_texts[:20])
                            reason = data.get("reason", "") if isinstance(data, dict) else ""
                            parts = [
                                f"[OCR] ❌ 未匹配: 目标='{target}'({mode}), 匹配候选={len(candidates)}个",
                                f"原因='{reason}'",
                            ]
                            if recog_list:
                                parts.append(f"已识别候选=[{recog_list}]")
                            if dbg:
                                parts.append(f"调试截图={dbg}")
                            if stage:
                                parts.append(f"诊断阶段={stage}")
                            parts.append(f"耗时={elapsed_ms}ms")
                            await c.runtime.log("warning", ", ".join(parts), n.id)
                            if not all_texts:
                                await c.runtime.log("warning", "[OCR] ⚠️ 没有识别到任何文字，可能原因：ROI区域为空/不正确、语言配置不对、OCR模型未加载、截图区域无文字", n.id)
                    elif strategy == "orb":
                        asset_id = params.get("assetId", "N/A")
                        good_matches = data.get("goodMatches", 0) if isinstance(data, dict) else 0
                        confidence = data.get("confidence", 0) if isinstance(data, dict) else 0
                        matched = data.get("matched", False) if isinstance(data, dict) else False
                        candidates = data.get("candidates", []) if isinstance(data, dict) else []
                        diag = data.get("orbDiag") if isinstance(data, dict) else None
                        dbg = (data or {}).get("debugScreenshot") or ""
                        attempts = data.get("adaptiveAttempts") if isinstance(data, dict) else None
                        if matched:
                            center = ((data.get("boundingRect") or {}).get("x"), (data.get("boundingRect") or {}).get("y"))
                            used_scale = data.get("usedScale"); used_thr = data.get("usedThreshold"); used_mf = data.get("usedMaxFeature")
                            extra = ""
                            if used_scale is not None or used_thr is not None:
                                extra = f" (scale={used_scale}, thr={used_thr}, mf={used_mf})"
                            await c.runtime.log("info", (
                                f"[ORB] ✅ 匹配成功: 模板assetId={asset_id}, 好匹配点={good_matches}, "
                                f"置信度={confidence:.3f}, 候选={len(candidates)}个, 位置={center}{extra}, 耗时={elapsed_ms}ms"
                            ), n.id)
                        else:
                            reason = data.get("reason", "")
                            diag_text = ""
                            if diag:
                                diag_text = (
                                    f", 场景KP={diag.get('sceneKP')} 模板KP={diag.get('templateKP')}"
                                )
                                if diag.get("orbError"):
                                    diag_text += f", ORB错误={diag['orbError']}"
                            attempt_text = ""
                            if attempts:
                                # 只总结前几个尝试里最大的 goodMatches
                                best_good = max([a.get("goodMatches", 0) for a in attempts] or [0])
                                attempt_text = f", 自适应尝试{len(attempts)}次(最高好匹配={best_good})"
                            parts = [
                                f"[ORB] ❌ 未匹配: 模板assetId={asset_id}, 好匹配点={good_matches}, 候选={len(candidates)}个",
                                f"原因='{reason}'",
                            ]
                            if diag_text:
                                parts.append(f"ORB诊断=[{diag_text.strip(', ')}]")
                            if attempt_text:
                                parts.append(attempt_text.lstrip(", "))
                            if dbg:
                                parts.append(f"调试截图={dbg}")
                            parts.append(f"耗时={elapsed_ms}ms")
                            await c.runtime.log("warning", ", ".join(parts), n.id)
                    if not data.get("matched"):
                        raise NodeExecutionError(data.get("reason", "not matched"), error_type="vision_low_confidence", retryable=True, details=data)
                    if data.get("boundingRect"):
                        last_region = data["boundingRect"]
                    elif data.get("polygon"):
                        xs = [p[0] for p in data["polygon"]]; ys = [p[1] for p in data["polygon"]]
                        origin = data.get("origin", {"x": 0, "y": 0})
                        last_region = {"x": int(origin["x"] + min(xs)), "y": int(origin["y"] + min(ys)), "width": int(max(xs) - min(xs)), "height": int(max(ys) - min(ys))}
                    result = {"strategy": strategy, "result": data}
                else:
                    raise ValueError("Unknown strategy: " + str(strategy))
                success = True
                output_name = strategy_spec.get("outputVariable", f"{strategy}Result")
                outputs[output_name] = result["result"]
                c.variables[output_name] = result["result"]
                overall = cfg.get("outputVariable", "visionResult")
                outputs[overall] = result
                c.variables[overall] = result
                index = strategies.index(strategy_spec)
                next_spec = strategies[index + 1] if index + 1 < len(strategies) else None
                chained = bool(strategy_spec.get("continueOnSuccess")) or bool(next_spec and next_spec.get("usePreviousMatchAsRoi"))
                if chained:
                    continue
                if strategy in {"ocr", "orb"}:
                    await self._perform_action(cfg, result["result"], c)
                return Result(outputs=outputs)
            except Exception as exc:
                elapsed_ms = int((time.perf_counter() - started) * 1000)
                errors.append(f"{strategy}: {exc}")
                await c.runtime.log("warning", f"[{strategy.upper()}] ⚠️ 策略失败 ({elapsed_ms}ms): {exc}", n.id, error=str(exc))
                output_name = strategy_spec.get("outputVariable", f"{strategy}Result")
                failure = {"matched": False, "error": str(exc)}
                outputs[output_name] = failure
                c.variables[output_name] = failure
            finally:
                if strategy in {"ocr", "orb"}: c.runtime.metrics.record_vision(str(strategy), (time.perf_counter() - started) * 1000, success)
        if outputs.get(cfg.get("outputVariable", "visionResult")):
            final = outputs[cfg.get("outputVariable", "visionResult")]
            if final.get("strategy") in {"ocr", "orb"}:
                await self._perform_action(cfg, final["result"], c)
            return Result(outputs=outputs)
        await c.runtime.log("error", f"所有识别策略均失败: {' | '.join(errors[-8:])}", n.id)
        raise NodeExecutionError("Hybrid location failed: " + " | ".join(errors[-8:]), error_type="vision_low_confidence", retryable=True)


class DomLocate(VisionAction):
    async def execute(self, n, c):
        clone = n.model_copy(deep=True); clone.config = {**n.config, "action": n.config.get("action", "locate"), "strategies": [{"type": "dom", "enabled": True, "outputVariable": n.config.get("outputVariable", "domResult")} ]}
        return await super().execute(clone, c)


class OcrLocate(VisionAction):
    async def execute(self, n, c):
        clone = n.model_copy(deep=True); clone.config = {**n.config, "action": n.config.get("action", "locate"), "strategies": [{"type": "ocr", "enabled": True, "outputVariable": n.config.get("outputVariable", "ocrResult")} ]}
        return await super().execute(clone, c)


class OrbLocate(VisionAction):
    async def execute(self, n, c):
        clone = n.model_copy(deep=True); clone.config = {**n.config, "action": n.config.get("action", "locate"), "strategies": [{"type": "orb", "enabled": True, "outputVariable": n.config.get("outputVariable", "orbResult")} ]}
        return await super().execute(clone, c)


class DesktopAction(VisionAction):
    async def execute(self, n, c):
        clone = n.model_copy(deep=True)
        strategies = [x for x in clone.config.get("strategies", []) if x.get("type") in {"ocr", "orb"}]
        if not strategies:
            strategies = [{"type": "ocr", "enabled": bool(clone.config.get("ocrParam")), "outputVariable": "ocrResult"}, {"type": "orb", "enabled": bool(clone.config.get("orbParam")), "outputVariable": "orbResult"}]
        clone.config = {**clone.config, "strategies": strategies}
        return await super().execute(clone, c)


class AdvancedWait:
    async def execute(self, n, c):
        cfg = interpolate(n.config, c.variables)
        kind = cfg.get("kind", "dom")
        timeout = int(cfg.get("timeoutMs", 10000))
        if kind == "dom": data = await c.clients.browser("/dom/wait", cfg)
        elif kind == "url": data = await c.clients.browser("/page/wait-url", cfg)
        elif kind == "network_idle": data = await c.clients.browser("/page/wait-load-state", {**cfg, "state": "networkidle"})
        elif kind in {"api", "response"}: data = await c.clients.browser("/network/wait-response", cfg)
        elif kind in {"text", "icon"}:
            path = "/ocr/scan" if kind == "text" else "/orb/match"
            expected = cfg.get("state", "appear") == "appear"
            end = asyncio.get_running_loop().time() + timeout / 1000
            last = None
            while asyncio.get_running_loop().time() < end:
                try:
                    last = await c.clients.vision(path, cfg.get("payload", cfg))
                    if bool(last.get("matched")) == expected: data = last; break
                except Exception:
                    if not expected: data = {"matched": False}; break
                await asyncio.sleep(int(cfg.get("pollIntervalMs", 300)) / 1000)
            else: raise TimeoutError(f"Wait {kind} timed out; last={last}")
        else: raise ValueError("Unsupported wait kind")
        return _output(cfg, c, data, "waitResult")


class WindowAction:
    async def execute(self, n, c):
        import platform
        if platform.system() != "Windows": raise RuntimeError("Window action is Windows only")
        import win32con, win32gui
        cfg = interpolate(n.config, c.variables); title = cfg.get("title", ""); matches = []
        def callback(hwnd, _):
            if win32gui.IsWindowVisible(hwnd) and title.lower() in win32gui.GetWindowText(hwnd).lower(): matches.append(hwnd)
        win32gui.EnumWindows(callback, None)
        if not matches: raise NodeExecutionError("Window not found: " + title, error_type="target_not_found", retryable=False)
        hwnd = matches[int(cfg.get("index", 0))]; action = cfg.get("action", "activate")
        if action == "activate": win32gui.ShowWindow(hwnd, win32con.SW_RESTORE); win32gui.SetForegroundWindow(hwnd)
        elif action == "minimize": win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
        elif action == "maximize": win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
        elif action == "close": win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
        elif action == "topmost": win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE)
        return Result(outputs={"window": {"handle": hwnd, "title": win32gui.GetWindowText(hwnd), "rect": win32gui.GetWindowRect(hwnd)}})


class Parallel:
    async def execute(self, n, c):
        cfg = interpolate(n.config, c.variables)
        branches = cfg.get("branches", [])
        if not branches: raise ValueError("parallel branches are empty")
        mode = cfg.get("mode", "all")
        tasks = [asyncio.create_task(c.runtime.execute_branch(b["startNodeId"] if isinstance(b, dict) else b, cfg.get("joinNodeId"), c.variables)) for b in branches]
        if mode == "any":
            done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in pending: task.cancel()
            values = [task.result() for task in done]
        else:
            values = await asyncio.gather(*tasks)
        merge = cfg.get("mergeStrategy", "last_wins")
        merged = dict(c.variables)
        if merge == "namespace":
            output = {f"branch{index}": value for index, value in enumerate(values)}
            c.variables.update(output); return Result(outputs=output)
        for value in values: merged.update({k: v for k, v in value.items() if not k.startswith("__")})
        delta = {k: v for k, v in merged.items() if c.variables.get(k) != v}
        c.variables.update(delta)
        return Result(outputs=delta)


class Subworkflow:
    async def execute(self, n, c):
        from .migrations import migrate_workflow
        from .models import Workflow
        from .runtime import Runtime
        cfg = interpolate(n.config, c.variables)
        raw = cfg.get("workflow") or json.loads(Path(cfg["path"]).read_text(encoding="utf-8"))
        raw, _ = migrate_workflow(raw)
        child = Runtime(c.runtime.bus, c.clients, parent=c.runtime)
        child.load(Workflow.model_validate(raw))
        await child.start(dict(cfg.get("variables") or c.variables), cfg.get("startNodeId"))
        await child.task
        if child.status.value != "completed": raise RuntimeError("Subworkflow failed: " + str(child.error or child.status.value))
        prefix = cfg.get("outputPrefix", "")
        out = {prefix + k: v for k, v in child.variables.items() if not k.startswith("__")}
        c.variables.update(out)
        return Result(outputs=out)


class Alert:
    async def execute(self, n, c):
        cfg = interpolate(n.config, c.variables)
        message = str(cfg.get("message", c.variables.get("lastError", "流程告警")))
        method = cfg.get("method", "log")
        if method == "http":
            async with httpx.AsyncClient(timeout=float(cfg.get("timeoutSeconds", 10))) as client:
                response = await client.post(cfg["url"], json={"message": message, "workflow": c.runtime.workflow.workflowName, "runId": c.runtime.run_id, "variables": cfg.get("includeVariables") and c.variables or None})
                response.raise_for_status()
        elif method == "popup":
            if os.name == "nt":
                import ctypes; ctypes.windll.user32.MessageBoxW(0, message, str(cfg.get("title", "Mixed-RPA 告警")), 0x30)
            else:
                await c.runtime.log("warning", message, n.id)
        else:
            path = Path(cfg.get("path", "alerts.log")); path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as file: file.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
        return Result(outputs={"alertSent": True, "alertMethod": method})


class Snapshot:
    async def execute(self, n, c):
        await c.runtime.save_snapshot(c.runtime.next(n.id, "success"))
        return Result(outputs={"snapshotId": c.runtime.last_snapshot_id})


class MouseAction:
    """
    鼠标操作节点：纯坐标驱动，不依赖视觉识别。
    动作：click / double_click / press_hold / release / hover / scroll_wheel
    按键：left / middle / right
    """

    async def _resolve_xy(self, cfg: dict[str, Any], c: Context, for_scroll: bool = False) -> tuple[int | None, int | None]:
        """
        根据 coordMode 决定目标坐标：
          - explicit: 使用 clickAtX/Y（或 scrollAtX/Y for scroll）
          - previous: 前一个视觉/OCR/DOM 节点输出的 screenX/screenY
          - cursor: 当前鼠标位置，不移动
        返回 (x, y) 或 (None, None)（cursor 模式表示不动）
        """
        mode = str(cfg.get("coordMode") or "explicit").lower()
        if mode == "cursor":
            return None, None

        if for_scroll and mode == "explicit":
            if isinstance(cfg.get("scrollAtX"), int) and isinstance(cfg.get("scrollAtY"), int):
                return int(cfg["scrollAtX"]), int(cfg["scrollAtY"])
            # scroll 模式下没填 scrollAtX/Y 也尝试前一个结果
        if mode == "explicit" or mode == "previous":
            sx, sy = None, None
            if mode == "explicit" and not for_scroll:
                if isinstance(cfg.get("clickAtX"), int) and isinstance(cfg.get("clickAtY"), int):
                    sx, sy = int(cfg["clickAtX"]), int(cfg["clickAtY"])
            # 兜底：explicit 没填或 previous 模式 → 找前一个视觉结果
            if sx is None or sy is None:
                sx, sy = _resolve_click_screen_xy({"screenX": None, "screenY": None}, c)
                if sx is None:
                    # 再扫一遍 variables
                    for _, v in (c.variables or {}).items():
                        if isinstance(v, dict) and isinstance(v.get("screenX"), int) and isinstance(v.get("screenY"), int):
                            sx, sy = int(v["screenX"]), int(v["screenY"])
                            break
            return sx, sy
        return None, None

    async def execute(self, n, c):
        cfg = interpolate(n.config, c.variables)
        action = str(cfg.get("action") or "click").lower()
        button = str(cfg.get("mouseButton") or "left").lower()
        btn_map = {"left": "primary", "right": "secondary", "middle": "middle"}
        vision_btn = btn_map.get(button, "primary")
        curve = bool(cfg.get("mouseCurve", True))

        await _behavior_delay(cfg, c)

        off_x = int(cfg.get("clickOffsetX", 0))
        off_y = int(cfg.get("clickOffsetY", 0))

        if action in {"click", "double_click"}:
            sx, sy = await self._resolve_xy(cfg, c)
            if sx is None or sy is None:
                raise NodeExecutionError(
                    "mouse_action click/double_click 需要坐标：请设置 clickAtX/Y，或选择 coordMode=previous 且前面有视觉/OCR/DOM 节点输出 screenX/screenY",
                    error_type="config_error", retryable=False)
            count = 2 if action == "double_click" else max(1, int(cfg.get("clickCount", 1)))
            x, y = sx + off_x, sy + off_y
            await c.clients.vision("/input/click", {
                "x": x, "y": y, "button": button,
                "curve": curve,
                "randomDelay": bool(cfg.get("randomDelay", True)),
                "pressDurationMinMs": int(cfg.get("pressDurationMinMs", 35)),
                "pressDurationMaxMs": int(cfg.get("pressDurationMaxMs", 130)),
                "count": count,
            })
            data = {"action": action, "x": x, "y": y, "button": button, "count": count}

        elif action == "press_hold":
            sx, sy = await self._resolve_xy(cfg, c)
            if sx is None or sy is None:
                raise NodeExecutionError("mouse_action press_hold 需要坐标（clickAtX/Y）", error_type="config_error", retryable=False)
            hold_ms = int(cfg.get("holdDurationMs", 1000))
            x, y = sx + off_x, sy + off_y
            await c.clients.vision("/input/press", {
                "x": x, "y": y, "button": button,
                "curve": curve, "holdMs": hold_ms,
            })
            data = {"action": "press_hold", "x": x, "y": y, "button": button,
                    "holdMs": hold_ms, "autoReleased": hold_ms > 0}

        elif action == "release":
            # release 模式：支持移动到某位置再松开，或原地松开
            sx, sy = None, None
            move_cursor = False
            # 如果用户填了 clickAtX/Y，或者 coordMode != cursor，则先移动再松开
            mode = str(cfg.get("coordMode") or "explicit").lower()
            if mode != "cursor":
                sx, sy = await self._resolve_xy(cfg, c)
                if sx is not None and sy is not None:
                    sx += off_x
                    sy += off_y
                    move_cursor = True
            await c.clients.vision("/input/release", {
                "button": button,
                "x": sx, "y": sy,
                "curve": curve,
                "moveCursor": move_cursor,
            })
            data = {"action": "release", "button": button, "moveCursor": move_cursor, "x": sx, "y": sy}

        elif action == "hover":
            sx, sy = await self._resolve_xy(cfg, c)
            if sx is None or sy is None:
                raise NodeExecutionError("mouse_action hover 需要坐标（clickAtX/Y）", error_type="config_error", retryable=False)
            dur = int(cfg.get("hoverDurationMs", 500))
            x, y = sx + off_x, sy + off_y
            await c.clients.vision("/input/hover", {"x": x, "y": y, "curve": curve, "durationMs": dur})
            data = {"action": "hover", "x": x, "y": y, "durationMs": dur}

        elif action == "scroll_wheel":
            dx = int(cfg.get("wheelDeltaX", 0))
            dy = int(cfg.get("wheelDeltaY", -3))
            sx, sy = await self._resolve_xy(cfg, c, for_scroll=True)
            # 如果没填 scrollAtX/Y，也可以用 clickAtX/Y 兜底（explicit 模式）
            if (sx is None or sy is None) and str(cfg.get("coordMode") or "explicit").lower() == "explicit":
                if isinstance(cfg.get("clickAtX"), int) and isinstance(cfg.get("clickAtY"), int):
                    sx, sy = int(cfg["clickAtX"]) + off_x, int(cfg["clickAtY"]) + off_y
            await c.clients.vision("/input/scroll", {
                "deltaX": dx, "deltaY": dy,
                "x": sx, "y": sy,
                "curve": curve,
            })
            data = {"action": "scroll_wheel", "deltaX": dx, "deltaY": dy,
                    "cursorX": sx, "cursorY": sy, "cursorMoved": sx is not None and sy is not None}

        else:
            raise NodeExecutionError(f"mouse_action 不支持的 action: {action}", error_type="config_error", retryable=False)

        return _output(cfg, c, data, cfg.get("outputVariable") or "mouseResult")


class KeyboardAction:
    """
    键盘输入节点：向系统输入文字或特殊按键（无需浏览器，配合系统录制使用）。
    动作：
      - input：逐个字符输入 text（间隔 intervalMinMs~intervalMaxMs 毫秒，模拟真人打字）
      - key：按下单个特殊按键（enter / tab / esc / space / backspace / delete 等）
    """

    async def execute(self, n, c):
        cfg = interpolate(n.config, c.variables)
        action = str(cfg.get("action") or "input").lower()
        await _behavior_delay(cfg, c)
        text = str(cfg.get("text") or "")
        if action == "key":
            key = str(cfg.get("key") or "enter").lower()
            await c.clients.vision("/input/key", {"key": key})
            data = {"action": "key", "key": key}
        else:
            await c.clients.vision("/input/key", {
                "key": "", "text": text,
                "intervalMinMs": int(cfg.get("intervalMinMs", 20)),
                "intervalMaxMs": int(cfg.get("intervalMaxMs", 80)),
            })
            data = {"action": "input", "text": text}
        return _output(cfg, c, data, cfg.get("outputVariable") or "keyResult")


def registry():
    from .plugins import load_plugins
    return load_plugins({
        "start": Start(), "log": Log(), "delay": Delay(), "set_variable": SetVariable(), "condition": Condition(),
        "loop": Loop(), "foreach": ForEach(), "csv_load": CsvLoad(), "http_request": HttpRequest(),
        "file_read": FileRead(), "file_write": FileWrite(), "clipboard": Clipboard(), "python_script": PythonScript(),
        "js_script": JsScript(), "browser_action": BrowserAction(), "mouse_action": MouseAction(),
        "keyboard_action": KeyboardAction(),
        "vision_action": VisionAction(), "dom_locate": DomLocate(),
        "ocr_locate": OcrLocate(), "orb_locate": OrbLocate(), "desktop_action": DesktopAction(), "advanced_wait": AdvancedWait(), "window_action": WindowAction(),
        "parallel": Parallel(), "subworkflow": Subworkflow(), "alert": Alert(), "snapshot": Snapshot(),
    })
