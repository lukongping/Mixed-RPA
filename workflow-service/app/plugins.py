from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
from typing import Any

from .config import PLUGIN_DIR


class PluginManager:
    def __init__(self, folder: Path = PLUGIN_DIR):
        self.folder = folder
        self.state_path = folder / "plugins.json"
        folder.mkdir(parents=True, exist_ok=True)
        if not self.state_path.exists():
            self.state_path.write_text("{}", encoding="utf-8")

    def _state(self) -> dict[str, Any]:
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def set_enabled(self, name: str, enabled: bool) -> None:
        state = self._state()
        state.setdefault(name, {})["enabled"] = enabled
        self.state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    def list(self) -> list[dict[str, Any]]:
        state = self._state()
        result = []
        for path in self.folder.glob("*.py"):
            if path.name.startswith("_"):
                continue
            result.append({"name": path.stem, "path": str(path), "enabled": state.get(path.stem, {}).get("enabled", True)})
        return result

    def install(self, filename: str, content: bytes) -> dict[str, Any]:
        if not filename.endswith(".py") or "/" in filename or "\\" in filename:
            raise ValueError("Only a single .py plugin file is accepted")
        path = self.folder / filename
        path.write_bytes(content)
        self.set_enabled(path.stem, True)
        return {"name": path.stem, "path": str(path), "enabled": True}

    def uninstall(self, name: str) -> None:
        (self.folder / f"{name}.py").unlink(missing_ok=True)
        state = self._state()
        state.pop(name, None)
        self.state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    def load(self, registry: dict[str, Any]) -> dict[str, Any]:
        state = self._state()
        legacy = Path(os.getenv("MIXED_RPA_PLUGIN_DIR", "plugins"))
        folders = [self.folder] + ([legacy] if legacy != self.folder else [])
        for folder in folders:
            if not folder.exists():
                continue
            for path in folder.glob("*.py"):
                if path.name.startswith("_") or not state.get(path.stem, {}).get("enabled", True):
                    continue
                spec = importlib.util.spec_from_file_location("mixed_rpa_plugin_" + path.stem, path)
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                    if callable(getattr(mod, "register", None)):
                        mod.register(registry)
        return registry


plugin_manager = PluginManager()


def load_plugins(registry: dict[str, Any]) -> dict[str, Any]:
    return plugin_manager.load(registry)
