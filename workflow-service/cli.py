from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

import httpx


def _read_workflow(path: str, password: str | None, run_password: str | None) -> dict[str, Any]:
    source = Path(path)
    text = source.read_text(encoding="utf-8").strip()
    if source.suffix.lower() == ".mrpa" or not text.startswith("{"):
        if not password:
            raise ValueError("Encrypted workflow requires --password")
        from app.security import decrypt_workflow

        result = decrypt_workflow(text, password, run_password)
        return result["workflow"]
    return json.loads(text)


async def run(path: str, url: str, variables: str | None, password: str | None, run_password: str | None) -> int:
    workflow = _read_workflow(path, password, run_password)
    overrides = json.loads(variables) if variables else {}
    async with httpx.AsyncClient(timeout=30, trust_env=False) as client:
        response = await client.post(
            f"{url.rstrip('/')}/api/workflow/start",
            json={"workflow": workflow, "variables": overrides},
        )
        response.raise_for_status()
        body = response.json()
        if body.get("code") != 0:
            raise RuntimeError(body.get("msg", "workflow start failed"))
        print(f"runId={body['data']['runId']}")
        while True:
            await asyncio.sleep(0.5)
            state_response = await client.get(f"{url.rstrip('/')}/api/workflow/status")
            state_response.raise_for_status()
            state = state_response.json()["data"]
            print(f"status={state['status']} node={state.get('currentNodeId')}")
            if state["status"] in {"completed", "failed", "stopped"}:
                return 0 if state["status"] == "completed" else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Mixed-RPA 2.0 command-line client")
    subcommands = parser.add_subparsers(dest="cmd", required=True)
    run_parser = subcommands.add_parser("run", help="Run a JSON or encrypted .mrpa workflow")
    run_parser.add_argument("workflow")
    run_parser.add_argument("--url", default="http://127.0.0.1:8765")
    run_parser.add_argument("--variables", help='JSON object, for example: {"name":"value"}')
    run_parser.add_argument("--password", help="Encryption password for .mrpa files")
    run_parser.add_argument("--run-password", help="Optional workflow run password")
    args = parser.parse_args()
    return asyncio.run(run(args.workflow, args.url, args.variables, args.password, args.run_password))


if __name__ == "__main__":
    raise SystemExit(main())
