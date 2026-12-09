from __future__ import annotations

import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any


class JsonRunLogger:
    def __init__(self, log_dir: Path, max_bytes: int = 10 * 1024 * 1024, backup_count: int = 5):
        self.log_dir = log_dir
        self.max_bytes = max_bytes
        self.backup_count = backup_count
        self._loggers: dict[str, logging.Logger] = {}

    def _get(self, run_id: str) -> logging.Logger:
        if run_id in self._loggers:
            return self._loggers[run_id]
        logger = logging.getLogger(f"mixed-rpa.{run_id}")
        logger.setLevel(logging.DEBUG)
        logger.propagate = False
        path = self.log_dir / f"{run_id}.jsonl"
        handler = RotatingFileHandler(path, maxBytes=self.max_bytes, backupCount=self.backup_count, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.handlers.clear()
        logger.addHandler(handler)
        self._loggers[run_id] = logger
        return logger

    def write(self, run_id: str, payload: dict[str, Any]) -> None:
        self._get(run_id).info(json.dumps(payload, ensure_ascii=False, default=str))
