"""Main orchestrator: ties together browser + LLM + reasoning + telegram + scheduler."""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any

from src.core.config import Settings, get_settings
from src.core.logger import get_logger
from src.knowledge.base import KnowledgeBase
from src.output.tracker import Tracker
from src.reasoning.agent import ReasoningAgent
from src.telegram.bot import TelegramBot

log = get_logger("orchestrator")


class Orchestrator:
    """Self-managing session controller.

    Lifecycle:
        setup → loop { search → analyze → decide → fill → apply → log } → tear down
    """

    def __init__(
        self,
        mode: str,
        max_jobs: int | None = None,
        keywords_override: str | None = None,
        location_override: str | None = None,
        source_override: str | None = None,
    ) -> None:
        self.settings: Settings = get_settings()
        self.mode = mode
        self.max_jobs = max_jobs or self.settings.max_jobs_per_session
        self.keywords = keywords_override or self.settings.default_keywords
        self.location = location_override or self.settings.default_location
        self.source_override = source_override

        self.kb = KnowledgeBase()
        self.tracker = Tracker()
        self.telegram = TelegramBot()
        self.agent = ReasoningAgent(
            kb=self.kb,
            tracker=self.tracker,
            telegram=self.telegram,
            mode=self.mode,
        )

        self._session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._applied = 0
        self._failed = 0
        self._skipped = 0

    async def run(self) -> int:
        """Main entry point. Returns process exit code."""
        log.info("orchestrator.start", session_id=self._session_id, mode=self.mode)
        if self.mode == "dry":
            return await self._run_dry()

        try:
            await self.telegram.start()
            await self.telegram.notify_session_start(
                session_id=self._session_id,
                max_jobs=self.max_jobs,
                keywords=self.keywords,
                location=self.location,
            )

            async with self.agent:  # opens browser + LLM clients
                await self._run_loop()

            await self.telegram.notify_session_end(
                applied=self._applied,
                failed=self._failed,
                skipped=self._skipped,
            )
            return 0

        except Exception as exc:
            log.exception("orchestrator.crashed", error=str(exc))
            await self.telegram.notify_error(f"Orchestrator crashed: {exc}")
            return 1
        finally:
            await self.telegram.stop()

    # ------------------------------------------------------------------ helpers

    async def _run_loop(self) -> None:
        for idx in range(self.max_jobs):
            log.info("session.step", step=idx + 1, total=self.max_jobs)
            result = await self.agent.process_one(
                idx=idx, keywords=self.keywords, location=self.location
            )
            if result.outcome == "applied":
                self._applied += 1
            elif result.outcome == "failed":
                self._failed += 1
            else:
                self._skipped += 1
            if result.halt:
                log.warning("session.halted", reason=result.halt_reason)
                break

    async def _run_dry(self) -> int:
        """Pipeline smoke test: no browser, no real LLM, just stub outputs."""
        log.info("orchestrator.dry_run")
        for idx in range(min(3, self.max_jobs)):
            await asyncio.sleep(0.05)
            log.info("dry.step", step=idx + 1, outcome="skipped")
        return 0
