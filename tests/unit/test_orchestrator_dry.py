"""Tests for the orchestrator in dry mode (no browser, no LLM)."""

from __future__ import annotations

import pytest

from src.orchestrator import Orchestrator


@pytest.mark.asyncio
async def test_dry_run_completes(isolated_data_dir, reset_kb_cache) -> None:
    o = Orchestrator(mode="dry", max_jobs=3)
    rc = await o.run()
    assert rc == 0
