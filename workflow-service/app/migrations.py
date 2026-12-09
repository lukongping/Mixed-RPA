from __future__ import annotations

import copy
from datetime import datetime, timezone
from typing import Any

CURRENT_SCHEMA = "2.0"


def migrate_workflow(raw: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Migrate legacy workflows without discarding unknown extension fields."""
    data = copy.deepcopy(raw)
    notes: list[str] = []
    version = str(data.get("schemaVersion") or "1.0")
    data.setdefault("globalVars", {})
    data.setdefault("nodes", [])
    data.setdefault("connections", [])
    data.setdefault("config", {})
    cfg = data["config"]
    cfg.setdefault("defaultVisionOrder", ["ocr", "orb"])
    cfg.setdefault("browserHeadless", False)
    cfg.setdefault("maxSteps", 10000)
    cfg.setdefault("ignoreAllDelays", False)
    cfg.setdefault("snapshotEnabled", True)
    cfg.setdefault("snapshotEveryNodes", 1)
    cfg.setdefault("locale", "zh-CN")

    for node in data["nodes"]:
        node.setdefault("config", {})
        node.setdefault("disabled", False)
        node.setdefault("breakpoint", False)
        node.setdefault("tags", [])
        ncfg = node["config"]
        if node.get("type") == "delay":
            if "mode" not in ncfg:
                ncfg["mode"] = "fixed"
                if "milliseconds" not in ncfg:
                    ncfg["milliseconds"] = 1000
                notes.append(f"delay:{node.get('id')} migrated to fixed mode")
        if node.get("type") == "vision_action":
            # Legacy implicit DOM -> OCR -> ORB chain.
            if "strategies" not in ncfg:
                order: list[str] = []
                if ncfg.get("dom"):
                    order.append("dom")
                order.extend([s for s in ncfg.get("visionOrder", cfg["defaultVisionOrder"]) if s in {"ocr", "orb"}])
                if not order:
                    order = ["dom", "ocr", "orb"]
                ncfg["strategies"] = [
                    {"type": s, "enabled": True, "outputVariable": f"{s}Result"}
                    for s in order
                ]
                notes.append(f"vision_action:{node.get('id')} received explicit strategy list")
            ncfg.setdefault("roiMode", "window")
            ncfg.setdefault("excludeRois", [])
            ncfg.setdefault("adaptiveVision", True)
        if "conditionalBreakpoint" not in node:
            node["conditionalBreakpoint"] = {"enabled": False, "variable": "", "operator": "equals", "value": None}

    data.setdefault("variableTypes", {})
    data.setdefault("assetManifest", {})
    data.setdefault("metadata", {})
    data.setdefault("workflowId", data.get("metadata", {}).get("workflowId"))
    data["schemaVersion"] = CURRENT_SCHEMA
    data["updateTime"] = datetime.now(timezone.utc).isoformat()
    if version != CURRENT_SCHEMA:
        notes.insert(0, f"schema {version} -> {CURRENT_SCHEMA}")
    return data, notes
