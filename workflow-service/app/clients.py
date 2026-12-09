from __future__ import annotations

import asyncio
import os
from typing import Any

import httpx

from .config import BROWSER_URL, VISION_URL

# vision-service 含 PaddleOCR, 启动后需要 60~120 秒才能绑定端口.
# 打包后如果用户一启动 App 就点 UI (框选 ROI / OCR 测试 / 开始工作流…),
#  workflow 代理 vision 的请求会立刻失败, 报 "Network Error / All connection
#  attempts failed", 用户误以为功能坏了, 其实就是 vision 还没 ready.
# 这里对 vision/browser 请求做显式的等待 + 重试: 最多 MAX_WAIT_SEC 秒,
# 直到端口 open + HTTP /health 返回, 超时再真正报失败.
VISION_MAX_WAIT_SEC = int(os.getenv("MIXED_RPA_VISION_MAX_WAIT", "180"))
BROWSER_MAX_WAIT_SEC = int(os.getenv("MIXED_RPA_BROWSER_MAX_WAIT", "60"))


class Clients:
    def __init__(self):
        # trust_env=False: 禁止 httpx 读取系统代理环境变量
        # (HTTP_PROXY / HTTPS_PROXY / ALL_PROXY / no_proxy / Windows 系统代理)。
        # 本地进程间通信（127.0.0.1:8765/8766/8767）一律走直连，
        # 否则用户若开了代理工具，请求会被转发到代理服务器 → 代理服务器不认识
        # 127.0.0.1 → 返回 502 Bad Gateway 或 直接拒绝连接。
        self.http = httpx.AsyncClient(
            timeout=httpx.Timeout(300, connect=15, pool=60),
            trust_env=False,
        )
        self._vision_ready = False
        self._browser_ready = False

    async def close(self) -> None:
        await self.http.aclose()

    async def _wait_port_ready(
        self,
        base: str,
        max_wait_sec: int,
    ) -> None:
        """等待 目标服务的 HTTP /health 端口 ready. 成功直接返回, 超时抛异常."""
        import time as _t
        t0 = _t.monotonic()
        deadline = t0 + max_wait_sec
        # 前 20 次 300ms 间隔 (6s 内快速响应), 之后 1s 间隔
        n = 0
        last_err = None
        while _t.monotonic() < deadline:
            try:
                resp = await self.http.get(
                    base.rstrip("/") + "/health",
                    timeout=httpx.Timeout(3, connect=2, read=2),
                )
                if resp.status_code < 500:
                    return
                last_err = f"health status={resp.status_code}"
            except Exception as e:
                last_err = f"{type(e).__name__}: {e}"
            n += 1
            await asyncio.sleep(0.3 if n < 20 else 1.0)
        raise RuntimeError(
            f"等待后端服务就绪超时 (> {max_wait_sec}s), 最后一个错误: {last_err}"
        )

    async def call(
        self,
        base: str,
        path: str,
        payload: dict[str, Any] | None = None,
        method: str = "POST",
    ) -> Any:
        # 根据 base 判断是 vision 还是 browser; 首次请求前 lazy 等待端口 ready
        if base == VISION_URL and not self._vision_ready:
            await self._wait_port_ready(base, VISION_MAX_WAIT_SEC)
            self._vision_ready = True
        if base == BROWSER_URL and not self._browser_ready:
            await self._wait_port_ready(base, BROWSER_MAX_WAIT_SEC)
            self._browser_ready = True

        # 再带一次容错重试: 中间偶发的 ConnectionError / 503 (vision
        # Paddle 还在初始化最后几步时, 端口开了但路由没 ready) 会被吞掉.
        last_exc: Exception | None = None
        for attempt in range(6):
            try:
                response = await self.http.request(
                    method, base + path, json=payload or {}
                )
                if 500 <= response.status_code < 600 and attempt < 5:
                    last_exc = RuntimeError(f"HTTP {response.status_code}")
                    await asyncio.sleep(0.5 * (attempt + 1))
                    continue
                try:
                    body = response.json()
                except Exception:
                    response.raise_for_status()
                    return response.text
                if response.is_error or body.get("code", 0) != 0:
                    raise RuntimeError(
                        body.get("msg") or f"Service error {response.status_code}"
                    )
                return body.get("data")
            except httpx.ConnectError as e:
                last_exc = e
                if attempt < 5:
                    await asyncio.sleep(0.5 * (attempt + 1))
                    continue
                raise
            except httpx.ReadTimeout as e:
                # OCR 首次识别可能非常慢 (Paddle lazy-init), 超时不再重试直接抛
                raise
            except RuntimeError as e:
                # 如果是 OCR 未加载 / ORB 失败等业务错误, 不重试, 直接抛给 UI
                raise
        if last_exc is not None:
            raise last_exc
        raise RuntimeError(f"Request failed after retries: {method} {base}{path}")

    async def browser(
        self,
        path: str,
        payload: dict[str, Any] | None = None,
        method: str = "POST",
    ) -> Any:
        return await self.call(BROWSER_URL, path, payload, method)

    async def vision(
        self,
        path: str,
        payload: dict[str, Any] | None = None,
        method: str = "POST",
    ) -> Any:
        return await self.call(VISION_URL, path, payload, method)
