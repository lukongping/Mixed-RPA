from __future__ import annotations

import asyncio
import json
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable

from .config import SCHEDULE_DIR

_DAY_NAMES = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


def _match_field(value: int, expression: str, minimum: int, maximum: int) -> bool:
    expression = expression.strip().lower()
    if expression == "*": return True
    for part in expression.split(","):
        if "/" in part:
            base, step_text = part.split("/", 1); step = int(step_text)
            if base == "*" and (value - minimum) % step == 0: return True
            part = base
        if "-" in part:
            left, right = part.split("-", 1)
            if int(left) <= value <= int(right): return True
        elif part and value == int(part): return True
    return False


def _cron_due(expression: str, now: datetime) -> bool:
    fields = expression.split()
    if len(fields) != 5: raise ValueError("Cron must contain five fields: minute hour day month weekday")
    minute, hour, day, month, weekday = fields
    weekday = str(_DAY_NAMES.get(weekday.lower(), weekday))
    return _match_field(now.minute, minute, 0, 59) and _match_field(now.hour, hour, 0, 23) and _match_field(now.day, day, 1, 31) and _match_field(now.month, month, 1, 12) and _match_field(now.weekday(), weekday, 0, 6)


class ScheduleManager:
    """Dependency-free minute-level scheduler with persistent schedule definitions."""
    def __init__(self, execute: Callable[[dict[str, Any]], Awaitable[None]]):
        self.execute = execute
        self.index = SCHEDULE_DIR / "schedules.json"
        self.task: asyncio.Task | None = None
        if not self.index.exists(): self.index.write_text("{}", encoding="utf-8")

    def _load(self) -> dict[str, Any]:
        try: return json.loads(self.index.read_text(encoding="utf-8"))
        except Exception: return {}

    def _save(self, items: dict[str, Any]) -> None: self.index.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")

    def start(self) -> None:
        if not self.task or self.task.done(): self.task = asyncio.create_task(self._loop())

    def shutdown(self) -> None:
        if self.task: self.task.cancel()

    async def _loop(self) -> None:
        while True:
            now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
            items = self._load(); changed = False
            for item in items.values():
                if not item.get("enabled") or item.get("useWindowsTaskScheduler"): continue
                try:
                    if self._due(item, now):
                        slot = now.isoformat()
                        if item.get("lastRunSlot") != slot:
                            item["lastRunSlot"] = slot; changed = True
                            asyncio.create_task(self._execute_safe(item))
                except Exception as exc:
                    item["lastError"] = str(exc); changed = True
            if changed: self._save(items)
            await asyncio.sleep(30)

    async def _execute_safe(self, item: dict[str, Any]) -> None:
        try: await self.execute(item)
        except Exception as exc:
            items = self._load()
            if item["id"] in items: items[item["id"]]["lastError"] = str(exc); self._save(items)

    def _due(self, item: dict[str, Any], now: datetime) -> bool:
        trigger = item.get("trigger", "cron")
        if trigger == "cron": return _cron_due(item.get("expression") or "0 * * * *", now)
        if trigger == "daily":
            hour, minute = map(int, (item.get("expression") or "09:00").split(":")); return now.hour == hour and now.minute == minute
        if trigger == "weekly":
            day, at = (item.get("expression") or "mon 09:00").split(); hour, minute = map(int, at.split(":")); return now.weekday() == _DAY_NAMES[day.lower()] and now.hour == hour and now.minute == minute
        if trigger == "once":
            run_at = datetime.fromisoformat(item["runAt"].replace("Z", "+00:00")); return now >= run_at.astimezone(timezone.utc) and not item.get("lastRunSlot")
        if trigger == "interval":
            seconds = max(60, int(item.get("intervalSeconds") or 60)); last = item.get("lastRunAt")
            if not last: item["lastRunAt"] = now.isoformat(); return True
            previous = datetime.fromisoformat(last); due = (now - previous).total_seconds() >= seconds
            if due: item["lastRunAt"] = now.isoformat()
            return due
        return False

    def put(self, item: dict[str, Any]) -> dict[str, Any]:
        item = dict(item); item["id"] = item.get("id") or str(uuid.uuid4()); item["updatedAt"] = datetime.now(timezone.utc).isoformat()
        items = self._load(); items[item["id"]] = item; self._save(items)
        if item.get("useWindowsTaskScheduler"): self._sync_windows_task(item)
        return item

    def delete(self, schedule_id: str) -> None:
        items = self._load(); item = items.pop(schedule_id, None); self._save(items)
        if item and item.get("useWindowsTaskScheduler"): subprocess.run(["schtasks", "/Delete", "/TN", f"Mixed-RPA-{schedule_id}", "/F"], check=False, capture_output=True)

    def list(self) -> list[dict[str, Any]]: return list(self._load().values())

    def _sync_windows_task(self, item: dict[str, Any]) -> None:
        import platform
        if platform.system() != "Windows": raise RuntimeError("Windows Task Scheduler is only available on Windows")
        trigger = item.get("trigger")
        if trigger not in {"daily", "once"}: raise ValueError("Windows Task Scheduler wrapper supports daily/once")
        cli = str(Path(__file__).parents[1] / "cli.py"); task = f'python "{cli}" run "{item["workflowPath"]}"'
        args = ["schtasks", "/Create", "/TN", f"Mixed-RPA-{item['id']}", "/TR", task, "/F"]
        if trigger == "daily": args += ["/SC", "DAILY", "/ST", item.get("expression") or "09:00"]
        else:
            dt = datetime.fromisoformat(item["runAt"].replace("Z", "+00:00")).astimezone(); args += ["/SC", "ONCE", "/SD", dt.strftime("%m/%d/%Y"), "/ST", dt.strftime("%H:%M")]
        result = subprocess.run(args, check=False, capture_output=True, text=True)
        if result.returncode: raise RuntimeError(result.stderr or result.stdout)
