from __future__ import annotations

import base64
import hashlib
import json
import mimetypes
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import ASSET_DIR


class AssetStore:
    def __init__(self, root: Path = ASSET_DIR):
        self.root = root
        self.index_path = root / "index.json"
        root.mkdir(parents=True, exist_ok=True)
        if not self.index_path.exists():
            self._save({})

    def _load(self) -> dict[str, Any]:
        try:
            return json.loads(self.index_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save(self, data: dict[str, Any]) -> None:
        tmp = self.index_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.index_path)

    def list(self) -> list[dict[str, Any]]:
        return sorted(self._load().values(), key=lambda x: x.get("updatedAt", ""), reverse=True)

    def get(self, asset_id: str, include_data: bool = False) -> dict[str, Any]:
        item = self._load().get(asset_id)
        if not item:
            raise KeyError(f"Asset not found: {asset_id}")
        out = dict(item)
        if include_data:
            out["imageBase64"] = base64.b64encode((self.root / item["filename"]).read_bytes()).decode("ascii")
        return out

    def create(self, name: str, image_base64: str, category: str = "default", tags: list[str] | None = None, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
        value = image_base64.split(",", 1)[-1]
        raw = base64.b64decode(value)
        digest = hashlib.sha256(raw).hexdigest()
        index = self._load()
        duplicate = next((x for x in index.values() if x.get("sha256") == digest), None)
        if duplicate:
            return duplicate
        asset_id = str(uuid.uuid4())
        filename = f"{asset_id}.png"
        (self.root / filename).write_bytes(raw)
        now = datetime.now(timezone.utc).isoformat()
        item = {"id": asset_id, "name": name, "filename": filename, "category": category, "tags": tags or [], "metadata": metadata or {}, "sha256": digest, "size": len(raw), "createdAt": now, "updatedAt": now}
        index[asset_id] = item
        self._save(index)
        return item

    def import_file(self, path: Path, category: str = "default") -> dict[str, Any]:
        mime = mimetypes.guess_type(path.name)[0] or "image/png"
        encoded = f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")
        return self.create(path.stem, encoded, category)

    def update(self, asset_id: str, **changes: Any) -> dict[str, Any]:
        index = self._load()
        if asset_id not in index:
            raise KeyError(asset_id)
        allowed = {k: v for k, v in changes.items() if k in {"name", "category", "tags", "metadata"}}
        index[asset_id].update(allowed)
        index[asset_id]["updatedAt"] = datetime.now(timezone.utc).isoformat()
        self._save(index)
        return index[asset_id]

    def delete(self, asset_id: str) -> None:
        index = self._load()
        item = index.pop(asset_id, None)
        if item:
            (self.root / item["filename"]).unlink(missing_ok=True)
            self._save(index)

    def cleanup(self, referenced_ids: set[str]) -> list[str]:
        removed = []
        for item in self.list():
            if item["id"] not in referenced_ids:
                self.delete(item["id"])
                removed.append(item["id"])
        return removed

    def resolve_base64(self, asset_id: str) -> str:
        return self.get(asset_id, True)["imageBase64"]

    def embed_workflow(self, workflow: dict[str, Any]) -> dict[str, Any]:
        import copy
        output = copy.deepcopy(workflow)
        manifest = {}
        for asset_id in collect_asset_ids(output):
            try: manifest[asset_id] = self.get(asset_id, True)
            except KeyError: manifest[asset_id] = {"id": asset_id, "missing": True}
        output["assetManifest"] = manifest
        return output

    def import_manifest(self, workflow: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
        import copy
        output = copy.deepcopy(workflow); mapping: dict[str, str] = {}
        for old_id, item in (output.get("assetManifest") or {}).items():
            if item.get("imageBase64"):
                created = self.create(item.get("name", old_id), item["imageBase64"], item.get("category", "imported"), item.get("tags", []), item.get("metadata", {}))
                mapping[old_id] = created["id"]
        output = replace_asset_ids(output, mapping)
        output["assetManifest"] = {mapping.get(k, k): {key: value for key, value in item.items() if key != "imageBase64"} for k, item in (workflow.get("assetManifest") or {}).items()}
        return output, mapping

    def export_bundle(self, target: Path, ids: set[str]) -> None:
        target.mkdir(parents=True, exist_ok=True)
        selected = {}
        for asset_id in ids:
            item = self.get(asset_id)
            shutil.copy2(self.root / item["filename"], target / item["filename"])
            selected[asset_id] = item
        (target / "index.json").write_text(json.dumps(selected, ensure_ascii=False, indent=2), encoding="utf-8")


def collect_asset_ids(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "assetId" and isinstance(item, str): found.add(item)
            else: found.update(collect_asset_ids(item))
    elif isinstance(value, list):
        for item in value: found.update(collect_asset_ids(item))
    return found


def replace_asset_ids(value: Any, mapping: dict[str, str]) -> Any:
    if isinstance(value, dict):
        return {key: mapping.get(item, item) if key == "assetId" and isinstance(item, str) else replace_asset_ids(item, mapping) for key, item in value.items()}
    if isinstance(value, list): return [replace_asset_ids(item, mapping) for item in value]
    return value
