from __future__ import annotations

import json
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .ai_assistant import diagnose, generate_workflow, optimize_workflow
from .assets import AssetStore
from .clients import Clients
from .distributed import AgentRegistry
from .events import EventBus
from .migrations import migrate_workflow
from .models import (
    AiGenerateRequest, AssetCreateRequest, DecryptRequest, DistributedAgentRequest,
    EncryptRequest, LoadRequest, PluginToggleRequest, Response, ScheduleRequest,
    StartRequest, VersionCreateRequest, VisionTestRequest, Workflow,
)
from .plugins import plugin_manager
from .runtime import Runtime
from .scheduler import ScheduleManager
from .security import decrypt_workflow, encrypt_workflow
from .versioning import VersionStore

bus = EventBus()
clients = Clients()
runtime = Runtime(bus, clients)
assets = AssetStore()
versions = VersionStore()
agents = AgentRegistry()


async def execute_schedule(item: dict[str, Any]) -> None:
    raw = json.loads(Path(item["workflowPath"]).read_text(encoding="utf-8"))
    migrated, _ = migrate_workflow(raw)
    child = Runtime(bus, clients, parent=runtime)
    child.load(Workflow.model_validate(migrated))
    await child.start(item.get("variables", {}))
    await child.task


scheduler = ScheduleManager(execute_schedule)


@asynccontextmanager
async def lifespan(app):
    scheduler.start()
    yield
    scheduler.shutdown()
    await clients.close()


app = FastAPI(title="Mixed-RPA Workflow Service", version="2.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(Exception)
async def errors(request: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"code": 1, "msg": str(exc), "data": None})


@app.get("/health")
async def health():
    return Response(data={"service": "workflow", "version": "2.0.0", "status": runtime.status})


def parse_workflow(value: dict[str, Any] | Workflow) -> tuple[Workflow, list[str]]:
    if isinstance(value, Workflow):
        raw = value.model_dump(mode="json")
    else:
        raw = value
    migrated, notes = migrate_workflow(raw)
    return Workflow.model_validate(migrated), notes


@app.post("/api/workflow/migrate")
async def migrate(request: LoadRequest):
    workflow, notes = parse_workflow(request.workflow)
    return Response(data={"workflow": workflow.model_dump(mode="json"), "notes": notes})


@app.post("/api/workflow/export")
async def export_workflow(payload: dict[str, Any]):
    workflow, notes = parse_workflow(payload["workflow"])
    raw = workflow.model_dump(mode="json")
    if payload.get("mode", "reference") == "embedded": raw = assets.embed_workflow(raw)
    return Response(data={"workflow": raw, "mode": payload.get("mode", "reference"), "migrationNotes": notes})


@app.post("/api/workflow/import")
async def import_workflow(payload: dict[str, Any]):
    imported, mapping = assets.import_manifest(payload["workflow"])
    workflow, notes = parse_workflow(imported)
    return Response(data={"workflow": workflow.model_dump(mode="json"), "assetMapping": mapping, "migrationNotes": notes})


@app.post("/api/workflow/load")
async def load(request: LoadRequest):
    workflow, notes = parse_workflow(request.workflow)
    runtime.load(workflow)
    return Response(data={**runtime.snapshot(), "migrationNotes": notes, "workflow": workflow.model_dump(mode="json")})


@app.post("/api/workflow/start")
async def start(request: StartRequest):
    if request.workflow:
        workflow, _ = parse_workflow(request.workflow)
        runtime.load(workflow)
    resume = runtime.snapshots.get(request.resumeSnapshotId) if request.resumeSnapshotId else None
    if resume and not runtime.workflow:
        workflow, _ = parse_workflow(resume["workflow"])
        runtime.load(workflow)
    return Response(data={"runId": await runtime.start(request.variables, request.startNodeId, resume)})


@app.post("/api/workflow/pause")
async def pause():
    await runtime.pause(); return Response(data=runtime.snapshot())


@app.post("/api/workflow/resume")
async def resume():
    await runtime.resume(); return Response(data=runtime.snapshot())


@app.post("/api/workflow/step")
async def step():
    await runtime.step(); return Response(data=runtime.snapshot())


@app.post("/api/workflow/stop")
async def stop():
    await runtime.stop(); return Response(data=runtime.snapshot())


@app.get("/api/workflow/status")
async def status():
    return Response(data=runtime.snapshot())


@app.get("/api/runtime/metrics")
async def metrics():
    return Response(data=runtime.metrics.report())


@app.get("/api/runtime/snapshots")
async def snapshots(runId: str | None = None):
    return Response(data=runtime.snapshots.list(runId))


@app.get("/api/runtime/snapshots/{snapshot_id}")
async def get_snapshot(snapshot_id: str):
    return Response(data=runtime.snapshots.get(snapshot_id))


@app.post("/api/vision/test")
async def vision_test(request: VisionTestRequest):
    payload = {**request.payload, "annotate": request.annotate}
    return Response(data=await clients.vision("/ocr/scan" if request.mode == "ocr" else "/orb/match", payload))


@app.get("/api/assets")
async def list_assets(): return Response(data=assets.list())


@app.post("/api/assets")
async def create_asset(request: AssetCreateRequest):
    return Response(data=assets.create(request.name, request.imageBase64, request.category, request.tags, request.metadata))


@app.post("/api/assets/import")
async def import_assets(payload: dict[str, Any]):
    result = [assets.create(item.get("name", str(uuid.uuid4())), item["imageBase64"], payload.get("category", "default"), item.get("tags", []), item.get("metadata", {})) for item in payload.get("files", [])]
    return Response(data=result)


@app.get("/api/assets/{asset_id}")
async def get_asset(asset_id: str, includeData: bool = False): return Response(data=assets.get(asset_id, includeData))


@app.patch("/api/assets/{asset_id}")
async def update_asset(asset_id: str, changes: dict[str, Any]): return Response(data=assets.update(asset_id, **changes))


@app.delete("/api/assets/{asset_id}")
async def delete_asset(asset_id: str): assets.delete(asset_id); return Response(data={"deleted": asset_id})


@app.post("/api/assets/cleanup")
async def cleanup_assets(payload: dict[str, Any]): return Response(data={"removed": assets.cleanup(set(payload.get("referencedIds", [])))})


@app.post("/api/versions")
async def create_version(request: VersionCreateRequest): return Response(data=versions.create(request.workflow, request.name, request.description))


@app.get("/api/versions/{workflow_id}")
async def list_versions(workflow_id: str): return Response(data=versions.list(workflow_id))


@app.get("/api/versions/{workflow_id}/{version_id}")
async def get_version(workflow_id: str, version_id: str): return Response(data=versions.get(workflow_id, version_id))


@app.post("/api/versions/{workflow_id}/{version_id}/rollback")
async def rollback_version(workflow_id: str, version_id: str): return Response(data=versions.get(workflow_id, version_id)["workflow"])


@app.post("/api/versions/diff")
async def diff_versions(payload: dict[str, Any]): return Response(data=versions.diff(payload["left"], payload["right"]))


@app.post("/api/security/encrypt")
async def encrypt(request: EncryptRequest):
    workflow = assets.embed_workflow(request.workflow) if request.embedAssets else request.workflow
    return Response(data={"payload": encrypt_workflow(workflow, request.password, readonly=request.readonly, run_password=request.runPassword, embed_assets=request.embedAssets)})


@app.post("/api/security/decrypt")
async def decrypt(request: DecryptRequest):
    result = decrypt_workflow(request.payload, request.password, request.runPassword)
    if result.get("policy", {}).get("embedAssets"):
        result["workflow"], result["assetMapping"] = assets.import_manifest(result["workflow"])
    return Response(data=result)


@app.get("/api/schedules")
async def list_schedules(): return Response(data=scheduler.list())


@app.post("/api/schedules")
async def put_schedule(request: ScheduleRequest): return Response(data=scheduler.put(request.model_dump(mode="json")))


@app.delete("/api/schedules/{schedule_id}")
async def delete_schedule(schedule_id: str): scheduler.delete(schedule_id); return Response(data={"deleted": schedule_id})


@app.get("/api/plugins")
async def list_plugins(): return Response(data=plugin_manager.list())


@app.post("/api/plugins/install")
async def install_plugin(payload: dict[str, Any]):
    import base64
    content = base64.b64decode(payload["contentBase64"]) if payload.get("contentBase64") else str(payload.get("content", "")).encode("utf-8")
    return Response(data=plugin_manager.install(payload.get("filename", "plugin.py"), content))


@app.post("/api/plugins/toggle")
async def toggle_plugin(request: PluginToggleRequest): plugin_manager.set_enabled(request.name, request.enabled); return Response(data={"name": request.name, "enabled": request.enabled})


@app.delete("/api/plugins/{name}")
async def uninstall_plugin(name: str): plugin_manager.uninstall(name); return Response(data={"deleted": name})


@app.post("/api/ai/optimize")
async def ai_optimize(payload: dict[str, Any]): return Response(data=optimize_workflow(payload))


@app.post("/api/ai/diagnose")
async def ai_diagnose(payload: dict[str, Any] | None = None): return Response(data=diagnose(payload or runtime.metrics.report()))


@app.post("/api/ai/generate")
async def ai_generate(request: AiGenerateRequest): return Response(data=generate_workflow(request.prompt, request.workflowName))


@app.get("/api/agents")
async def list_agents(): return Response(data=list(agents.agents.values()))


@app.post("/api/agents/register")
async def register_agent(request: DistributedAgentRequest): return Response(data=agents.register(request.model_dump(mode="json")))


@app.post("/api/agents/{agent_id}/heartbeat")
async def agent_heartbeat(agent_id: str, payload: dict[str, Any]): return Response(data=agents.heartbeat(agent_id, payload))


@app.post("/api/agents/jobs")
async def enqueue_job(payload: dict[str, Any]): payload.setdefault("id", str(uuid.uuid4())); return Response(data=agents.enqueue(payload))


@app.get("/api/agents/{agent_id}/jobs/next")
async def pull_job(agent_id: str): return Response(data=agents.pull(agent_id))


@app.websocket("/ws/runtime")
async def ws(socket: WebSocket):
    await socket.accept(); queue = bus.subscribe()
    try:
        await socket.send_json({"event": "runtime.snapshot", "data": runtime.snapshot()})
        while True: await socket.send_json(await queue.get())
    except WebSocketDisconnect: pass
    finally: bus.unsubscribe(queue)
