from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from app.expression import check_breakpoint, safe_eval
from app.migrations import migrate_workflow
from app.models import ConditionalBreakpoint, Node, Workflow
from app.nodes import Context, Delay, PythonScript
from app.security import decrypt_workflow, encrypt_workflow
from app.versioning import VersionStore


def test_migration_keeps_legacy_behavior():
    raw = {
        "schemaVersion": "1.0",
        "workflowName": "legacy",
        "nodes": [
            {"id": "d", "type": "delay", "config": {"milliseconds": 1}},
            {"id": "v", "type": "vision_action", "config": {"dom": {"selector": "#ok"}, "ocrParam": {"targetText": "OK"}, "orbParam": {"templateBase64": "x"}}},
        ],
        "connections": [],
    }
    migrated, notes = migrate_workflow(raw)
    assert migrated["schemaVersion"] == "2.0"
    assert migrated["nodes"][0]["config"]["mode"] == "fixed"
    assert [x["type"] for x in migrated["nodes"][1]["config"]["strategies"]] == ["dom", "ocr", "orb"]
    assert notes


def test_expression_fallback_and_functions():
    assert safe_eval("items[99]", {"items": [1]}, fallback="missing") == "missing"
    assert safe_eval("default(value, 'x')", {"value": None}) == "x"
    assert safe_eval("md5('abc')", {}) == "900150983cd24fb0d6963f7d28e17f72"


def test_conditional_breakpoint():
    assert check_breakpoint(ConditionalBreakpoint(enabled=True, variable="count", operator="gte", value=3), {"count": 4})
    assert check_breakpoint(ConditionalBreakpoint(enabled=True, operator="expression", expression="count > 2"), {"count": 4})


def test_security_roundtrip_and_readonly_policy():
    workflow = {"schemaVersion": "2.0", "workflowName": "secret", "nodes": [], "connections": []}
    payload = encrypt_workflow(workflow, "pass", readonly=True, run_password="run")
    result = decrypt_workflow(payload, "pass", "run")
    assert result["workflow"]["workflowName"] == "secret"
    assert result["policy"]["readonly"] is True
    with pytest.raises(PermissionError):
        decrypt_workflow(payload, "pass", "bad")


def test_version_diff(tmp_path: Path):
    store = VersionStore(tmp_path)
    left = {"nodes": [{"id": "a", "type": "log", "config": {"message": "a"}}], "connections": []}
    right = {"nodes": [{"id": "a", "type": "log", "config": {"message": "b"}}, {"id": "b", "type": "delay", "config": {}}], "connections": []}
    diff = store.diff(left, right)
    assert diff["nodes"]["added"][0]["id"] == "b"
    assert diff["nodes"]["modified"][0]["id"] == "a"


class DummyRuntime:
    def __init__(self, ignore: bool = False):
        self.workflow = Workflow.model_validate({"workflowName": "t", "nodes": [], "connections": [], "config": {"ignoreAllDelays": ignore}})
        self.logs = []
    async def log(self, *args, **kwargs): self.logs.append((args, kwargs))


@pytest.mark.asyncio
async def test_delay_ignore_switch():
    runtime = DummyRuntime(True)
    result = await Delay().execute(Node(id="d", type="delay", config={"mode": "random", "minMilliseconds": 1000, "maxMilliseconds": 1000}), Context({}, None, runtime))
    assert result.outputs["actualDelayMs"] == 0


@pytest.mark.asyncio
async def test_python_sandbox_executes_and_blocks_import():
    runtime = DummyRuntime()
    node = Node(id="p", type="python_script", config={"sandbox": True, "scriptTimeoutMs": 2000, "code": "result = sum([1,2,3])"})
    result = await PythonScript().execute(node, Context({}, None, runtime))
    assert result.outputs["scriptResult"] == 6
    blocked = Node(id="p2", type="python_script", config={"sandbox": True, "scriptTimeoutMs": 2000, "code": "import os\nresult=1"})
    with pytest.raises(Exception):
        await PythonScript().execute(blocked, Context({}, None, runtime))


def test_asset_embed_import(tmp_path: Path):
    import base64
    from app.assets import AssetStore
    store = AssetStore(tmp_path)
    item = store.create("sample", base64.b64encode(b"not-a-real-png").decode())
    workflow = {"nodes": [{"config": {"orbParam": {"assetId": item["id"]}}}], "assetManifest": {}}
    embedded = store.embed_workflow(workflow)
    assert embedded["assetManifest"][item["id"]]["imageBase64"]
    imported, mapping = store.import_manifest(embedded)
    assert imported["nodes"][0]["config"]["orbParam"]["assetId"] == mapping[item["id"]]


@pytest.mark.asyncio
async def test_nested_orb_then_ocr_strategy_uses_sub_roi():
    from app.nodes import VisionAction

    class Metrics:
        def record_vision(self, *args): pass
    class Assets:
        def resolve_base64(self, _): return "template"
    class Runtime2(DummyRuntime):
        def __init__(self):
            super().__init__(); self.metrics = Metrics(); self.asset_store = Assets()
    class Clients:
        def __init__(self): self.calls = []
        async def browser(self, path, payload): self.calls.append((path, payload)); return {}
        async def vision(self, path, payload):
            self.calls.append((path, payload))
            if path == "/orb/match": return {"matched": True, "screenX": 120, "screenY": 140, "boundingRect": {"x": 100, "y": 110, "width": 200, "height": 80}, "confidence": .9}
            if path == "/ocr/scan":
                assert payload["roiMode"] == "screen"
                assert payload["roi"]["x"] == 100
                return {"matched": True, "screenX": 160, "screenY": 150, "text": "处理"}
            if path == "/input/click": return {"clicked": True}
            raise AssertionError(path)
    clients = Clients(); runtime = Runtime2()
    node = Node(id="v", type="vision_action", config={
        "action": "click", "roiMode": "screen", "roi": {"x": 0, "y": 0, "width": 500, "height": 300},
        "strategies": [
            {"type": "orb", "enabled": True, "outputVariable": "image", "continueOnSuccess": True},
            {"type": "ocr", "enabled": True, "outputVariable": "text", "usePreviousMatchAsRoi": True},
        ],
        "orbParam": {"templateBase64": "template"}, "ocrParam": {"targetText": "处理"},
    })
    result = await VisionAction().execute(node, Context({}, clients, runtime))
    assert result.outputs["image"]["confidence"] == .9
    assert result.outputs["text"]["text"] == "处理"
    assert [x[0] for x in clients.calls].count("/input/click") == 1


def test_cron_matcher():
    from datetime import datetime, timezone
    from app.scheduler import _cron_due
    assert _cron_due("30 8 * * mon", datetime(2026, 8, 3, 8, 30, tzinfo=timezone.utc))
    assert not _cron_due("31 8 * * mon", datetime(2026, 8, 3, 8, 30, tzinfo=timezone.utc))
