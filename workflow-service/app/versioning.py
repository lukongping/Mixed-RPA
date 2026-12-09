from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import VERSION_DIR


class VersionStore:
    def __init__(self, root: Path = VERSION_DIR):
        self.root = root
        root.mkdir(parents=True, exist_ok=True)

    def _folder(self, workflow_id: str) -> Path:
        folder = self.root / workflow_id
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def create(self, workflow: dict[str, Any], name: str, description: str = "") -> dict[str, Any]:
        workflow_id = str(workflow.get("workflowId") or workflow.get("workflowName") or "workflow").replace("/", "_")
        version_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        record = {"id": version_id, "workflowId": workflow_id, "name": name, "description": description, "createdAt": now, "workflow": workflow}
        (self._folder(workflow_id) / f"{version_id}.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        return {k: v for k, v in record.items() if k != "workflow"}

    def list(self, workflow_id: str) -> list[dict[str, Any]]:
        result = []
        for path in self._folder(workflow_id).glob("*.json"):
            try:
                item = json.loads(path.read_text(encoding="utf-8"))
                item.pop("workflow", None)
                result.append(item)
            except Exception:
                continue
        return sorted(result, key=lambda x: x.get("createdAt", ""), reverse=True)

    def get(self, workflow_id: str, version_id: str) -> dict[str, Any]:
        path = self._folder(workflow_id) / f"{version_id}.json"
        if not path.exists():
            raise KeyError(version_id)
        return json.loads(path.read_text(encoding="utf-8"))

    def diff(self, left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
        lnodes = {n["id"]: n for n in left.get("nodes", [])}
        rnodes = {n["id"]: n for n in right.get("nodes", [])}
        added = [rnodes[k] for k in rnodes.keys() - lnodes.keys()]
        removed = [lnodes[k] for k in lnodes.keys() - rnodes.keys()]
        modified = []
        for node_id in lnodes.keys() & rnodes.keys():
            before, after = lnodes[node_id], rnodes[node_id]
            if before != after:
                fields = {}
                for key in set(before) | set(after):
                    if before.get(key) != after.get(key):
                        fields[key] = {"before": before.get(key), "after": after.get(key)}
                modified.append({"id": node_id, "fields": fields})
        ledges = {json.dumps(e, sort_keys=True, ensure_ascii=False) for e in left.get("connections", [])}
        redges = {json.dumps(e, sort_keys=True, ensure_ascii=False) for e in right.get("connections", [])}
        return {"nodes": {"added": added, "removed": removed, "modified": modified}, "connections": {"added": [json.loads(x) for x in redges - ledges], "removed": [json.loads(x) for x in ledges - redges]}}
