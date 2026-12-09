from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


class AgentRegistry:
    def __init__(self):
        self.agents: dict[str, dict[str, Any]] = {}
        self.jobs: list[dict[str, Any]] = []

    def register(self, data: dict[str, Any]) -> dict[str, Any]:
        item = {**data, "lastSeen": datetime.now(timezone.utc).isoformat(), "status": "online"}
        self.agents[data["agentId"]] = item
        return item

    def heartbeat(self, agent_id: str, metrics: dict[str, Any] | None = None) -> dict[str, Any]:
        if agent_id not in self.agents:
            raise KeyError(agent_id)
        self.agents[agent_id]["lastSeen"] = datetime.now(timezone.utc).isoformat()
        self.agents[agent_id]["metrics"] = metrics or {}
        return self.agents[agent_id]

    def enqueue(self, job: dict[str, Any]) -> dict[str, Any]:
        self.jobs.append(job)
        return job

    def pull(self, agent_id: str) -> dict[str, Any] | None:
        capabilities = set(self.agents.get(agent_id, {}).get("capabilities", []))
        for i, job in enumerate(self.jobs):
            required = set(job.get("requiredCapabilities", []))
            if required <= capabilities:
                return self.jobs.pop(i)
        return None
