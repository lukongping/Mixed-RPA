from __future__ import annotations

import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any


class Metrics:
    def __init__(self):
        self.started_at = time.time()
        self.node: dict[str, dict[str, Any]] = defaultdict(lambda: {"count": 0, "success": 0, "failure": 0, "totalMs": 0.0, "maxMs": 0.0})
        self.vision: dict[str, dict[str, Any]] = defaultdict(lambda: {"count": 0, "success": 0, "totalMs": 0.0})

    def record_node(self, node_id: str, duration_ms: float, success: bool) -> None:
        item = self.node[node_id]
        item["count"] += 1
        item["success" if success else "failure"] += 1
        item["totalMs"] += duration_ms
        item["maxMs"] = max(item["maxMs"], duration_ms)

    def record_vision(self, strategy: str, duration_ms: float, success: bool) -> None:
        item = self.vision[strategy]
        item["count"] += 1
        item["success"] += int(success)
        item["totalMs"] += duration_ms

    def report(self) -> dict[str, Any]:
        nodes = {}
        for key, item in self.node.items():
            nodes[key] = {**item, "averageMs": item["totalMs"] / max(item["count"], 1)}
        vision = {}
        for key, item in self.vision.items():
            vision[key] = {**item, "averageMs": item["totalMs"] / max(item["count"], 1)}
        return {"uptimeSeconds": time.time() - self.started_at, "nodes": nodes, "vision": vision}

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(self.report(), ensure_ascii=False, indent=2), encoding="utf-8")
