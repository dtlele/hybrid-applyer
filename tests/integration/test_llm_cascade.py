"""Integration tests for the LLM cascade (mocked OpenRouter)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from src.llm.cascade import LLMCascade, Tier


@pytest.mark.asyncio
async def test_cascade_short_circuits_at_tier_1(isolated_data_dir, reset_kb_cache) -> None:
    """If tier 1 returns a valid response, tier 2-4 are never called."""
    # Pre-populate KB
    from src.knowledge.base import KnowledgeBase

    kb = KnowledgeBase()
    kb.save("test prompt", "cached answer")
    for _ in range(3):
        kb._touch("test prompt")

    cascade = LLMCascade(kb=kb)
    result = await cascade.query("test prompt", context_hint="test prompt", max_tier=Tier.VISION)
    assert result.tier == Tier.KB
    assert result.text == "cached answer"
    assert result.cost_usd == 0.0


@pytest.mark.asyncio
async def test_cascade_records_stats(isolated_data_dir, reset_kb_cache) -> None:
    cascade = LLMCascade()

    # Mock the OpenAI client
    fake_response = AsyncMock()
    fake_response.choices = [AsyncMock()]
    fake_response.choices[0].message.content = '{"answer": "mocked"}'
    fake_response.usage.prompt_tokens = 100
    fake_response.usage.completion_tokens = 50

    with patch.object(cascade, "_openai") as mock_client:
        mock_client.chat.completions.create = AsyncMock(return_value=fake_response)
        result = await cascade.query("hello", max_tier=Tier.HAIKU)

    assert result.tier == Tier.HAIKU
    assert "mocked" in result.text
    assert cascade.stats.calls == 1
    assert cascade.stats.by_tier[Tier.HAIKU] == 1
