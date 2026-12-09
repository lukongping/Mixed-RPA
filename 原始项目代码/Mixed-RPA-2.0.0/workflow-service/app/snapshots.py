from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import SNAPSHOT_DIR


class SnapshotStore:
    def __init__(self, root: Path = SNAPSHOT_DIR):
        self.root = root
        root.mkdir(parents=True, exist_ok=True)

    def save(self, run_id: str, data: dict[str, Any]) -> str:
        snapshot_id = str(uuid.uuid4())
        record = {"snapshotId": snapshot_id, "runId": run_id, "createdAt": datetime.now(timezone.utc).isoformat(), **data}
        path = self.root / f"{snapshot_id}.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        tmp.replace(path)
        return snapshot_id

    def get(self, snapshot_id: str) -> dict[str, Any]:
        path = self.root / f"{snapshot_id}.json"
        if not path.exists():
            raise KeyError(snapshot_id)
        return json.loads(path.read_text(encoding="utf-8"))

    def list(self, run_id: str | None = None) -> list[dict[str, Any]]:
        items = []
        for path in self.root.glob("*.json"):
            try:
                item = json.loads(path.read_text(encoding="utf-8"))
                if not run_id or item.get("runId") == run_id:
                    item.pop("variables", None)
                    item.pop("workflow", None)
                    items.append(item)
            except Exception:
                continue
        return sorted(items, key=lambda x: x.get("createdAt", ""), reverse=True)
