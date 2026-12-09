from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any


class JsonRunLogger:
    def __init__(self, log_dir: Path, max_bytes: int = 10 * 1024 * 1024, backup_count: int = 5):
        self.log_dir = log_dir
        self.max_bytes = max_bytes
        self.backup_count = backup_count
        self._lock = threading.Lock()
        self._files: dict[str, Any] = {}

    def write(self, run_id: str, payload: dict[str, Any]) -> None:
        with self._lock:
            path = self.log_dir / f"{run_id}.jsonl"
            line = json.dumps(payload, ensure_ascii=False, default=str) + "\n"
            try:
                with open(path, "a", encoding="utf-8") as f:
                    f.write(line)
            except PermissionError:
                pass

    def close(self, run_id: str) -> None:
        pass
