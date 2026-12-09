from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(os.getenv("MIXED_RPA_HOME", Path.home() / ".mixed-rpa"))
RUNTIME_DIR = Path(os.getenv("MIXED_RPA_RUNTIME_DIR", BASE_DIR / "runtime"))
DATA_DIR = Path(os.getenv("MIXED_RPA_DATA_DIR", BASE_DIR / "data"))
ASSET_DIR = Path(os.getenv("MIXED_RPA_ASSET_DIR", DATA_DIR / "assets"))
VERSION_DIR = Path(os.getenv("MIXED_RPA_VERSION_DIR", DATA_DIR / "versions"))
SCHEDULE_DIR = Path(os.getenv("MIXED_RPA_SCHEDULE_DIR", DATA_DIR / "schedules"))
PLUGIN_DIR = Path(os.getenv("MIXED_RPA_PLUGIN_DIR", DATA_DIR / "plugins"))
AI_CONFIG_PATH = Path(os.getenv("MIXED_RPA_AI_CONFIG", DATA_DIR / "ai_config.json"))
SNAPSHOT_DIR = Path(os.getenv("MIXED_RPA_SNAPSHOT_DIR", RUNTIME_DIR / "snapshots"))
LOG_DIR = Path(os.getenv("MIXED_RPA_LOG_DIR", RUNTIME_DIR / "logs"))
REPORT_DIR = Path(os.getenv("MIXED_RPA_REPORT_DIR", RUNTIME_DIR / "reports"))
BROWSER_URL = os.getenv("MIXED_RPA_BROWSER_URL", "http://127.0.0.1:8767")
VISION_URL = os.getenv("MIXED_RPA_VISION_URL", "http://127.0.0.1:8766")

for folder in (RUNTIME_DIR, DATA_DIR, ASSET_DIR, VERSION_DIR, SCHEDULE_DIR, PLUGIN_DIR, SNAPSHOT_DIR, LOG_DIR, REPORT_DIR):
    folder.mkdir(parents=True, exist_ok=True)
