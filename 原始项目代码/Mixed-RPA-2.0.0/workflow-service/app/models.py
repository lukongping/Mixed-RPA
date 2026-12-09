from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Status(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPING = "stopping"
    COMPLETED = "completed"
    FAILED = "failed"
    STOPPED = "stopped"


class Position(BaseModel):
    x: float = 0
    y: float = 0


class ConditionalBreakpoint(BaseModel):
    enabled: bool = False
    variable: str = ""
    operator: Literal["equals", "contains", "gt", "gte", "lt", "lte", "truthy", "expression"] = "equals"
    value: Any = None
    expression: str | None = None


class Node(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    type: str
    name: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)
    position: Position | None = None
    disabled: bool = False
    breakpoint: bool = False
    conditionalBreakpoint: ConditionalBreakpoint | None = None
    note: str | None = None
    color: str | None = None
    tags: list[str] = Field(default_factory=list)


class Edge(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str | None = None
    source: str
    target: str
    sourceHandle: str | None = None
    targetHandle: str | None = None


class WorkflowConfig(BaseModel):
    model_config = ConfigDict(extra="allow")
    defaultVisionOrder: list[str] = Field(default_factory=lambda: ["ocr", "orb"])
    browserHeadless: bool = False
    maxSteps: int = 10000
    ignoreAllDelays: bool = False
    logLevel: str = "info"
    logMaxBytes: int = 10 * 1024 * 1024
    logBackupCount: int = 5
    snapshotEnabled: bool = True
    snapshotEveryNodes: int = 1
    behaviorProfile: str | None = None
    locale: str = "zh-CN"


class Workflow(BaseModel):
    model_config = ConfigDict(extra="allow")
    schemaVersion: str = "2.0"
    workflowName: str
    createTime: str | None = None
    updateTime: str | None = None
    workflowId: str | None = None
    nodes: list[Node]
    connections: list[Edge]
    globalVars: dict[str, Any] = Field(default_factory=dict)
    variableTypes: dict[str, str] = Field(default_factory=dict)
    config: WorkflowConfig = Field(default_factory=WorkflowConfig)
    assetManifest: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)


class Response(BaseModel):
    code: int = 0
    msg: str = "ok"
    data: Any = None


class LoadRequest(BaseModel):
    workflow: dict[str, Any] | Workflow


class StartRequest(BaseModel):
    workflow: dict[str, Any] | Workflow | None = None
    variables: dict[str, Any] = Field(default_factory=dict)
    startNodeId: str | None = None
    resumeSnapshotId: str | None = None


class VisionTestRequest(BaseModel):
    mode: Literal["ocr", "orb"] = "ocr"
    payload: dict[str, Any]
    annotate: bool = True


class AssetCreateRequest(BaseModel):
    name: str
    imageBase64: str
    category: str = "default"
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class VersionCreateRequest(BaseModel):
    workflow: dict[str, Any]
    name: str
    description: str = ""


class EncryptRequest(BaseModel):
    workflow: dict[str, Any]
    password: str
    readonly: bool = False
    runPassword: str | None = None
    embedAssets: bool = True


class DecryptRequest(BaseModel):
    payload: str
    password: str
    runPassword: str | None = None


class ScheduleRequest(BaseModel):
    id: str | None = None
    name: str
    workflowPath: str
    trigger: Literal["once", "interval", "cron", "daily", "weekly"] = "cron"
    expression: str | None = None
    intervalSeconds: int | None = None
    runAt: str | None = None
    enabled: bool = True
    variables: dict[str, Any] = Field(default_factory=dict)
    useWindowsTaskScheduler: bool = False


class PluginToggleRequest(BaseModel):
    name: str
    enabled: bool


class AiGenerateRequest(BaseModel):
    prompt: str
    workflowName: str = "AI生成流程"


class DistributedAgentRequest(BaseModel):
    agentId: str
    name: str
    capabilities: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
