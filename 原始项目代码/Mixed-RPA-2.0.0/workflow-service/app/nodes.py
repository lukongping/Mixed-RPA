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
        if mode == "while":
            go = bool(safe_eval(str(interpolate(n.config.get("expression", "False"), c.variables)), c.variables, False))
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


class BrowserAction:
    ROUTES = {"start": "/browser/start", "close": "/browser/close", "navigate": "/page/navigate", "click": "/dom/click", "double_click": "/dom/double-click", "input": "/dom/input", "extract_text": "/dom/text", "wait": "/dom/wait", "js": "/page/evaluate", "scroll": "/page/scroll", "screenshot": "/page/screenshot", "hover": "/dom/hover", "drag": "/dom/drag", "wait_response": "/network/wait-response", "auto_close_popups": "/page/auto-close-popups", "load_environment": "/environment/load"}
    async def execute(self, n, c):
        cfg = interpolate(n.config, c.variables)
        action = cfg.get("action")
        if action not in self.ROUTES: raise ValueError("Unsupported browser action: " + str(action))
        await _behavior_delay(cfg, c)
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
                    if action not in {"none", "locate", "extract"}:
                        await _behavior_delay(cfg, c)
                    if action == "hover": data = await c.clients.browser("/dom/hover", dom)
                    elif action in {"drag", "slider"}: data = await c.clients.browser("/dom/drag", {**dom, "targetSelector": cfg.get("targetSelector"), "targetIndex": cfg.get("targetIndex", 0)})
                    else: data = await c.clients.browser("/dom/action", {**dom, "action": action if action in {"click", "double_click", "input", "extract_text"} else "locate"})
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
                    data = await c.clients.vision("/ocr/scan" if strategy == "ocr" else "/orb/match", payload)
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
                errors.append(f"{strategy}: {exc}")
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
        raise NodeExecutionError("Hybrid location failed: " + " | ".join(errors[-8:]), error_type="vision_low_confidence", retryable=True)


class DomLocate(VisionAction):
    async def execute(self, n, c):
        clone = n.model_copy(deep=True); clone.config = {**n.config, "action": "locate", "strategies": [{"type": "dom", "enabled": True, "outputVariable": n.config.get("outputVariable", "domResult")} ]}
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


def registry():
    from .plugins import load_plugins
    return load_plugins({
        "start": Start(), "log": Log(), "delay": Delay(), "set_variable": SetVariable(), "condition": Condition(),
        "loop": Loop(), "foreach": ForEach(), "csv_load": CsvLoad(), "http_request": HttpRequest(),
        "file_read": FileRead(), "file_write": FileWrite(), "clipboard": Clipboard(), "python_script": PythonScript(),
        "js_script": JsScript(), "browser_action": BrowserAction(), "vision_action": VisionAction(), "dom_locate": DomLocate(),
        "ocr_locate": OcrLocate(), "orb_locate": OrbLocate(), "desktop_action": DesktopAction(), "advanced_wait": AdvancedWait(), "window_action": WindowAction(),
        "parallel": Parallel(), "subworkflow": Subworkflow(), "alert": Alert(), "snapshot": Snapshot(),
    })
