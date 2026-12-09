"""大模型 AI 提供方：OpenAI 兼容接口（DeepSeek / OpenAI / 通义等）。

- 配置（baseUrl / apiKey / model）持久化到 ai_config.json
- 未配置或调用失败时，调用方回退到本地规则（ai_assistant 内的模板逻辑）
"""
from __future__ import annotations

import json
from typing import Any

import httpx

from .config import AI_CONFIG_PATH

DEFAULT_BASE_URL = "https://api.deepseek.com/v1"
DEFAULT_MODEL = "deepseek-chat"
# 用户手动保存配置时允许留空的字段
ALLOWED_KEYS = ("baseUrl", "apiKey", "model")


def get_ai_config() -> dict[str, Any]:
    try:
        return json.loads(AI_CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_ai_config(cfg: dict[str, Any]) -> dict[str, Any]:
    cleaned = {k: str(cfg.get(k) or "").strip() for k in ALLOWED_KEYS}
    AI_CONFIG_PATH.write_text(json.dumps(cleaned, ensure_ascii=False, indent=2), encoding="utf-8")
    return cleaned


def is_configured() -> bool:
    cfg = get_ai_config()
    return bool(cfg.get("baseUrl") and cfg.get("apiKey") and cfg.get("model"))


async def chat(messages: list[dict[str, str]], temperature: float = 0.2, timeout: float = 120.0) -> str:
    """调用 OpenAI 兼容 /chat/completions 接口，返回首个回复文本。失败抛 httpx 异常。"""
    cfg = get_ai_config()
    base = (cfg.get("baseUrl") or DEFAULT_BASE_URL).rstrip("/")
    payload = {
        "model": cfg.get("model") or DEFAULT_MODEL,
        "messages": messages,
        "temperature": temperature,
        "stream": False,
    }
    headers = {"Authorization": f"Bearer {cfg.get('apiKey')}", "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(f"{base}/chat/completions", json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as e:
        raise RuntimeError(f"AI 返回格式异常: {e}") from e


async def test_connection() -> dict[str, Any]:
    """最小请求验证配置是否可用。"""
    if not is_configured():
        return {"ok": False, "error": "请先填写并保存 AI 配置（Base URL / API Key / 模型）"}
    try:
        text = await chat([{"role": "user", "content": "ping"}], temperature=0)
        return {"ok": True, "message": (text or "").strip()[:200]}
    except Exception as e:  # httpx/HTTPStatusError/网络错误等
        return {"ok": False, "error": str(e)[:300]}
