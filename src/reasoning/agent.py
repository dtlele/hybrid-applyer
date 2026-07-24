"""Self-managing reasoning agent.

Pattern: OBSERVE → THINK → DECIDE → ACT → VERIFY → (loop if needed)

The agent wraps a browser session and a cascade, and runs a single
job-application attempt at a time. It uses the cascade for the "think"
step, the knowledge base for known patterns, and the Telegram bot to
ask the user for approval on edge cases.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from enum import Enum
from typing import Any

from src.browser.manager import BrowserManager
from src.core.config import get_settings
from src.core.logger import get_logger
from src.form_filler.smart_filler import SmartFormFiller
from src.jobs.sources.linkedin import LinkedInSource
from src.knowledge.base import KnowledgeBase
from src.llm.cascade import LLMCascade, Tier
from src.output.tracker import Tracker
from src.telegram.bot import TelegramBot

log = get_logger("reasoning.agent")


class Outcome(str, Enum):
    APPLIED = "applied"
    FAILED = "failed"
    SKIPPED = "skipped"
    PENDING = "pending"


@dataclass
class ProcessResult:
    outcome: Outcome
    halt: bool = False
    halt_reason: str | None = None
    job_id: str | None = None
    job_title: str | None = None
    company: str | None = None
    notes: str = ""


class ReasoningAgent:
    """The main loop executor. Owns the browser, the cascade, and the user loop."""

    def __init__(
        self,
        kb: KnowledgeBase,
        tracker: Tracker,
        telegram: TelegramBot,
        mode: str = "hybrid",
    ) -> None:
        self.kb = kb
        self.tracker = tracker
        self.telegram = telegram
        self.mode = mode
        self.cascade = LLMCascade(kb=kb)
        self.browser = BrowserManager()
        self.filler: SmartFormFiller | None = None
        self.source: LinkedInSource | None = None
        self._step_count = 0

    async def __aenter__(self) -> "ReasoningAgent":
        await self.browser.start()
        self.filler = SmartFormFiller(self.browser, self.kb, self.cascade)
        self.source = LinkedInSource(self.browser)
        return self

    async def __aexit__(self, *exc) -> None:
        await self.browser.close()

    async def process_one(
        self, *, idx: int, keywords: str, location: str
    ) -> ProcessResult:
        """Run one job: search → decide → fill → apply → log."""
        self._step_count += 1
        log.info("agent.step", step=self._step_count, idx=idx)

        try:
            # 1) Open search results
            if not await self.source.goto_search(keywords=keywords, location=location):
                return ProcessResult(Outcome.FAILED, halt=True, halt_reason="search_unavailable")

            # 2) Click job card at idx
            if not await self.source.click_job_at_index(idx):
                return ProcessResult(Outcome.SKIPPED, notes="no_job_at_index")

            # 3) Read job info from the DOM
            job = await self.source.read_job_details()
            if not job or not job.title:
                return ProcessResult(Outcome.SKIPPED, notes="could_not_read_job")

            log.info("agent.job_loaded", title=job.title, company=job.company)

            # 4) Decide: should we apply?
            decision = await self._decide_apply(job)
            if not decision.should_apply:
                await self.tracker.record(
                    job=job, outcome=Outcome.SKIPPED, reason=decision.reason
                )
                await self.telegram.notify_job_decision(job, decision)
                return ProcessResult(Outcome.SKIPPED, notes=decision.reason, job_title=job.title)

            # 5) Ask Telegram for approval (in hybrid mode)
            if self.mode == "hybrid":
                approved = await self.telegram.ask_apply_approval(job, decision)
                if not approved:
                    return ProcessResult(Outcome.SKIPPED, notes="user_rejected", job_title=job.title)

            # 6) Apply
            outcome = await self._apply(job)
            await self.tracker.record(job=job, outcome=outcome.outcome, reason=outcome.notes)
            await self.telegram.notify_application_result(job, outcome)
            return outcome

        except Exception as exc:
            log.exception("agent.error", error=str(exc))
            await self.telegram.notify_error(f"Agent error on step {idx}: {exc}")
            return ProcessResult(Outcome.FAILED, notes=str(exc), halt=True, halt_reason="exception")

    # ------------------------------------------------------------------ helpers

    async def _decide_apply(self, job: Any) -> Any:
        """Use the cascade to decide whether to apply for a job."""
        from src.jobs.sources.base import Decision

        # Build a structured prompt
        prompt = f"""Decide whether to apply for this job.

USER PROFILE (summary):
- Role: {get_settings().default_keywords}
- Location: {get_settings().default_location}
- Seniority ceiling: {get_settings().skip_levels_above}

JOB:
- Title: {get_job(job, 'title')}
- Company: {get_job(job, 'company')}
- Location: {get_job(job, 'location')}
- Description (truncated): {(get_job(job, 'description') or '')[:1500]}

Respond ONLY in JSON:
{{
  "should_apply": true|false,
  "score": 1-10,
  "reason": "one sentence in Italian",
  "red_flags": []
}}
"""
        result = await self.cascade.query(prompt, json_mode=True, max_tier=Tier.SMART)
        try:
            import json

            data = json.loads(result.text)
            return Decision(
                should_apply=bool(data.get("should_apply", False)),
                score=int(data.get("score", 0)),
                reason=str(data.get("reason", "")),
                red_flags=list(data.get("red_flags", [])),
                tier=result.tier.value,
                cost_usd=result.cost_usd,
            )
        except Exception:
            log.warning("decision.parse_failed", raw=result.text[:200])
            return Decision(should_apply=False, score=0, reason="parse_error", tier=result.tier.value)

    async def _apply(self, job: Any) -> ProcessResult:
        """Click Apply (Easy Apply) and fill the form via the smart filler."""
        if not self.filler or not self.source:
            return ProcessResult(Outcome.FAILED, notes="agent_not_started")

        if not await self.source.click_apply_button():
            return ProcessResult(Outcome.FAILED, notes="no_apply_button")

        result = await self.filler.fill_until_done(job, self.telegram)
        return ProcessResult(
            outcome=Outcome.APPLIED if result.success else Outcome.FAILED,
            job_title=job.title,
            company=job.company,
            notes=result.notes,
        )


def get_job(job: Any, key: str) -> str:
    """Safe getter for job dataclass or dict."""
    if hasattr(job, key):
        return str(getattr(job, key, "") or "")
    if isinstance(job, dict):
        return str(job.get(key, "") or "")
    return ""
