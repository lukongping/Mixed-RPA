from __future__ import annotations

from typing import Any

import httpx

from .config import BROWSER_URL, VISION_URL


class Clients:
    def __init__(self):
        self.http = httpx.AsyncClient(timeout=httpx.Timeout(60, connect=10))

    async def close(self) -> None:
        await self.http.aclose()

    async def call(self, base: str, path: str, payload: dict[str, Any] | None = None, method: str = "POST") -> Any:
        response = await self.http.request(method, base + path, json=payload or {})
        try:
            body = response.json()
        except Exception:
            response.raise_for_status()
            return response.text
        if response.is_error or body.get("code", 0) != 0:
            raise RuntimeError(body.get("msg") or f"Service error {response.status_code}")
        return body.get("data")

    async def browser(self, path: str, payload: dict[str, Any] | None = None, method: str = "POST") -> Any:
        return await self.call(BROWSER_URL, path, payload, method)

    async def vision(self, path: str, payload: dict[str, Any] | None = None) -> Any:
        return await self.call(VISION_URL, path, payload)
