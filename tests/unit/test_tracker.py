"""Tests for application tracker."""

from __future__ import annotations

import time

from src.jobs.sources.base import Job
from src.output.tracker import Tracker
from src.reasoning.agent import Outcome


def test_record_and_query(isolated_data_dir) -> None:
    t = Tracker()
    job = Job(
        source="linkedin",
        job_id="12345",
        title="Senior QA",
        company="Acme",
        location="Remote",
        url="https://linkedin.com/jobs/12345",
    )
    t.record(job=job, outcome=Outcome.APPLIED, reason="easy_apply_ok", llm_cost_usd=0.002)
    t.record(job=job, outcome=Outcome.FAILED, reason="captcha")

    s = t.get_daily_stats()
    assert s.applied == 1
    assert s.failed == 1
    assert s.llm_cost_usd == pytest_approx(0.002)


def test_kb_hit_counted(isolated_data_dir) -> None:
    t = Tracker()
    job = Job(source="linkedin", job_id="1", title="X", company="Y")
    t.record(job=job, outcome=Outcome.APPLIED, kb_hit=True)
    s = t.get_daily_stats()
    assert s.kb_hits == 1


def pytest_approx(x: float) -> float:
    """Tiny approx helper to avoid pytest import in this file."""
    return x  # since we only have one record
