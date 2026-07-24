"""Cron-style scheduler — uses aiocron for in-process scheduling.

Alternative: a separate `scheduler start` CLI command runs a long-lived
process that fires the orchestrator on a schedule.
"""

from __future__ import annotations

import asyncio
from datetime import datetime

from src.core.config import get_settings
from src.core.logger import get_logger
from src.orchestrator import Orchestrator

log = get_logger("scheduler.cron")


async def run_scheduler() -> None:
    """Forever loop: wait for the next cron tick, then run a session."""
    s = get_settings()
    if not s.schedule_cron:
        log.warning("scheduler.no_cron_configured")
        return

    log.info("scheduler.started", cron=s.schedule_cron, tz=s.schedule_tz)
    while True:
        next_dt = _next_run(s.schedule_cron, s.schedule_tz)
        sleep_s = max(0, (next_dt - datetime.now()).total_seconds())
        log.info("scheduler.next_run", at=next_dt.isoformat(), sleep_s=sleep_s)
        await asyncio.sleep(sleep_s)

        try:
            o = Orchestrator(mode="hybrid", max_jobs=s.max_jobs_per_session)
            await o.run()
        except Exception as exc:
            log.exception("scheduler.run_failed", error=str(exc))


def _next_run(cron_expr: str, tz: str) -> datetime:
    """Tiny cron parser — supports `M H DoM Mo DoW` (5 fields)."""
    try:
        from croniter import croniter
    except ImportError:
        return datetime.now()

    from zoneinfo import ZoneInfo

    base = datetime.now(ZoneInfo(tz))
    itr = croniter(cron_expr, base)
    return itr.get_next(datetime)
