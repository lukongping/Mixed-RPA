from __future__ import annotations

import asyncio
import base64
import copy
import time
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .assets import AssetStore
from .config import LOG_DIR, REPORT_DIR, RUNTIME_DIR
from .errors import NodeExecutionError, classify_error
from .expression import check_breakpoint
from .logging_store import JsonRunLogger
from .metrics import Metrics
from .models import Node, Status, Workflow
from .nodes import Context, Result, registry
from .snapshots import SnapshotStore


class Runtime:
    def __init__(self, bus, clients, *, parent: "Runtime | None" = None):
        self.bus = bus
        self.clients = clients
        self.parent = parent
        self.registry = registry()
        self.workflow: Workflow | None = None
        self.variables: dict[str, Any] = {}
        self.status = Status.IDLE
        self.current: str | None = None
        self.error: str | None = None
        self.run_id: str | None = None
        self.task: asyncio.Task | None = None
        self.pause_gate = asyncio.Event()
        self.pause_gate.set()
        self.stop_requested = False
        self.step_once = False
        self.metrics = Metrics()
        self.asset_store = parent.asset_store if parent else AssetStore()
        self.snapshots = parent.snapshots if parent else SnapshotStore()
        self.file_logger = JsonRunLogger(LOG_DIR)
        self.last_snapshot_id: str | None = None
        self._node_counter = 0
        self._output_history: list[dict[str, Any]] = []  # 按节点执行顺序存 outputs（scroll等节点回溯screenX/screenY用）

    def load(self, workflow: Workflow) -> None:
        if self.status in {Status.RUNNING, Status.PAUSED}:
            raise RuntimeError("Cannot load while running")
        self.workflow = workflow
        self.variables = copy.deepcopy(workflow.globalVars)
        self.file_logger = JsonRunLogger(LOG_DIR, workflow.config.logMaxBytes, workflow.config.logBackupCount)
        self.status = Status.IDLE
        self.error = None

    async def start(self, variables: dict[str, Any] | None = None, start: str | None = None, resume: dict[str, Any] | None = None) -> str:
        if not self.workflow:
            raise RuntimeError("No workflow loaded")
        if self.task and not self.task.done():
            raise RuntimeError("Already running")
        self.variables = copy.deepcopy(resume.get("variables") if resume else {**self.workflow.globalVars, **(variables or {})})
        self.status = Status.RUNNING
        self.error = None
        self.run_id = str(uuid.uuid4())
        self.stop_requested = False
        self.pause_gate.set()
        start_node = resume.get("nextNodeId") if resume else start
        self.task = asyncio.create_task(self.run(start_node))
        return self.run_id

    async def pause(self) -> None:
        self.status = Status.PAUSED
        self.pause_gate.clear()
        await self.bus.publish("runtime.status", {"status": self.status})
        await self.save_snapshot(self.current)

    async def resume(self) -> None:
        self.status = Status.RUNNING
        self.pause_gate.set()
        await self.bus.publish("runtime.status", {"status": self.status})

    async def step(self) -> None:
        self.step_once = True
        self.pause_gate.set()

    async def stop(self) -> None:
        self.stop_requested = True
        self.status = Status.STOPPING
        self.pause_gate.set()
        await self.bus.publish("runtime.status", {"status": self.status})

    def snapshot(self) -> dict[str, Any]:
        return {"runId": self.run_id, "status": self.status, "currentNodeId": self.current, "variables": self.variables, "error": self.error, "snapshotId": self.last_snapshot_id}

    async def log(self, level: str, message: str, node: str | None = None, **extra: Any) -> None:
        levels = {"debug": 10, "info": 20, "warning": 30, "error": 40}
        configured = self.workflow.config.logLevel if self.workflow else "debug"
        if levels.get(level, 20) < levels.get(configured, 20):
            return
        payload = {"timestamp": datetime.now(timezone.utc).isoformat(), "level": level, "message": message, "nodeId": node, **extra}
        await self.bus.publish("runtime.log", payload)
        if self.run_id:
            self.file_logger.write(self.run_id, payload)

    async def run(self, start: str | None) -> None:
        assert self.workflow
        nodes = {n.id: n for n in self.workflow.nodes}
        current = start or self.find_start()
        steps = 0
        await self.bus.publish("runtime.started", {"runId": self.run_id, "workflow": self.workflow.workflowName})
        try:
            while current:
                if self.stop_requested:
                    self.status = Status.STOPPED
                    break
                if steps >= self.workflow.config.maxSteps:
                    raise RuntimeError("maxSteps exceeded")
                await self.pause_gate.wait()
                node = nodes.get(current)
                if not node:
                    raise RuntimeError("Node missing: " + current)
                self.current = node.id
                await self.bus.publish("node.started", {"nodeId": node.id, "nodeType": node.type})
                if (node.breakpoint or check_breakpoint(node.conditionalBreakpoint, self.variables)) and not self.step_once:
                    self.status = Status.PAUSED
                    self.pause_gate.clear()
                    await self.bus.publish("runtime.breakpoint", {"nodeId": node.id, "conditional": not node.breakpoint})
                    await self.save_snapshot(node.id)
                    await self.pause_gate.wait()
                started = time.perf_counter()
                success = False
                try:
                    result = await self.execute(node)
                    success = result.success
                finally:
                    self.metrics.record_node(node.id, (time.perf_counter() - started) * 1000, success)
                self.variables.update(result.outputs)
                # 将本次 outputs 记录到 history，供 scroll_wheel 等节点回溯屏幕坐标
                self._output_history.append({"nodeId": node.id, "outputs": dict(result.outputs or {})})
                if len(self._output_history) > 500:  # 防内存泄露
                    self._output_history = self._output_history[-200:]
                await self.bus.publish("node.completed", {"nodeId": node.id, "success": result.success, "route": result.route, "outputs": result.outputs})
                current = self.next(node.id, result.route)
                steps += 1
                self._node_counter += 1
                if self.workflow.config.snapshotEnabled and self._node_counter % max(1, self.workflow.config.snapshotEveryNodes) == 0:
                    await self.save_snapshot(current)
                if self.step_once:
                    self.step_once = False
                    self.status = Status.PAUSED
                    self.pause_gate.clear()
                    await self.bus.publish("runtime.status", {"status": self.status})
            if self.status not in {Status.STOPPED, Status.FAILED}:
                self.status = Status.COMPLETED
        except Exception as exc:
            self.status = Status.FAILED
            self.error = str(exc)
            await self.log("error", str(exc), self.current, traceback=traceback.format_exc())
            await self.save_snapshot(self.current)
        finally:
            self.current = None
            if self.run_id:
                self.metrics.save(REPORT_DIR / f"{self.run_id}.json")
            await self.bus.publish("runtime.finished", self.snapshot())

    async def execute(self, node: Node) -> Result:
        if node.disabled:
            return Result()
        executor = self.registry.get(node.type)
        if not executor:
            raise RuntimeError("No executor: " + node.type)
        policy = node.config.get("retryPolicy", {})
        legacy_retries = int(node.config.get("nodeRetryCount", node.config.get("retryCount", 0)))
        max_attempts = int(policy.get("maxAttempts", legacy_retries + 1))
        max_attempts = max(1, max_attempts)
        last: Exception | None = None
        for attempt in range(1, max_attempts + 1):
            try:
                timeout_ms = int(node.config.get("timeoutMs", 30000))
                return await asyncio.wait_for(executor.execute(node, Context(self.variables, self.clients, self)), timeout=max(0.05, timeout_ms / 1000))
            except Exception as exc:
                last = exc
                error_type = classify_error(exc)
                rule = policy.get("byErrorType", {}).get(error_type, {})
                retryable = exc.retryable if isinstance(exc, NodeExecutionError) and exc.retryable is not None else rule.get("retry")
                if retryable is None:
                    retryable = error_type in {"network_timeout", "vision_low_confidence", "unknown"}
                await self.log("warning", f"Node attempt {attempt}/{max_attempts} failed [{error_type}]: {exc}", node.id, errorType=error_type)
                if attempt >= max_attempts or not retryable:
                    break
                if node.config.get("scrollOnRetry"):
                    try:
                        await self.clients.browser("/page/scroll", {"deltaY": int(node.config.get("scrollDeltaY", 600))})
                    except Exception as scroll_error:
                        await self.log("debug", "Scroll retry unavailable: " + str(scroll_error), node.id)
                delay_ms = int(rule.get("delayMs", policy.get("delayMs", node.config.get("retryDelayMs", 300))))
                await asyncio.sleep(max(0, delay_ms) / 1000)
        await self.failure_artifact(node)
        if self.next(node.id, "failure"):
            error = {"nodeId": node.id, "message": str(last), "type": classify_error(last or RuntimeError())}
            self.variables["lastError"] = error
            return Result(success=False, route="failure", outputs={"lastError": error})
        raise last or RuntimeError("Unknown node failure")

    async def execute_branch(self, start_node_id: str, stop_at: str | None = None, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        assert self.workflow
        local = copy.deepcopy(variables if variables is not None else self.variables)
        child = Runtime(self.bus, self.clients, parent=self)
        child.load(self.workflow)
        child.variables = local
        nodes = {n.id: n for n in self.workflow.nodes}
        current = start_node_id
        steps = 0
        while current and current != stop_at:
            if steps >= self.workflow.config.maxSteps:
                raise RuntimeError("Parallel branch maxSteps exceeded")
            node = nodes[current]
            result = await child.execute(node)
            child.variables.update(result.outputs)
            current = child.next(node.id, result.route)
            steps += 1
        return child.variables

    async def save_snapshot(self, next_node_id: str | None) -> None:
        if not self.run_id or not self.workflow:
            return
        try:
            self.last_snapshot_id = self.snapshots.save(self.run_id, {"status": self.status.value, "currentNodeId": self.current, "nextNodeId": next_node_id, "variables": self.variables, "workflow": self.workflow.model_dump(mode="json"), "metrics": self.metrics.report()})
            await self.bus.publish("runtime.snapshot.saved", {"snapshotId": self.last_snapshot_id, "runId": self.run_id})
        except Exception as exc:
            await self.log("warning", "Snapshot save failed: " + str(exc), self.current)

    async def failure_artifact(self, node: Node) -> None:
        try:
            data = await self.clients.browser("/page/screenshot", {"fullPage": False})
            encoded = data.get("imageBase64") if isinstance(data, dict) else None
            if encoded:
                folder = RUNTIME_DIR / "artifacts" / (self.run_id or "unknown")
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / f"{node.id}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}.png"
                path.write_bytes(base64.b64decode(encoded))
                await self.log("info", "Failure screenshot saved: " + str(path), node.id, artifact=str(path))
        except Exception as exc:
            await self.log("debug", "Failure screenshot unavailable: " + str(exc), node.id)

    def find_start(self) -> str:
        assert self.workflow
        starts = [n.id for n in self.workflow.nodes if n.type == "start"]
        if starts:
            return starts[0]
        targets = {e.target for e in self.workflow.connections}
        roots = [n.id for n in self.workflow.nodes if n.id not in targets]
        if not roots:
            raise RuntimeError("Cannot determine start node")
        return roots[0]

    def next(self, source: str, route: str) -> str | None:
        assert self.workflow
        outgoing = [e for e in self.workflow.connections if e.source == source]
        exact = [e for e in outgoing if (e.sourceHandle or "success") == route]
        if exact:
            return exact[0].target
        default = [e for e in outgoing if e.sourceHandle in (None, "success")]
        return default[0].target if default else None
