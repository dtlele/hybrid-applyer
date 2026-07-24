"""Tests for the knowledge base."""

from __future__ import annotations

import pytest

from src.knowledge.base import KnowledgeBase


@pytest.fixture
def kb(isolated_data_dir) -> KnowledgeBase:
    return KnowledgeBase()


def test_save_and_get_exact(kb: KnowledgeBase) -> None:
    kb.save("email", "mauro@example.com", tier="haiku", confidence=0.9)
    # First get: hits=0, below threshold → not returned
    assert kb.get_exact("email") is None
    # Manually bump hits to pass threshold
    for _ in range(kb._stats.__class__.__init__.__doc__ and 3 or 3):
        # Simulate 3 successful uses
        kb._touch("email")
    assert kb.get_exact("email") == "mauro@example.com"


def test_fuzzy_match(kb: KnowledgeBase) -> None:
    kb.save("phone number", "+39 333 1234567", tier="haiku")
    for _ in range(3):
        kb._touch("phone number")
    res = kb.find_similar("Phone Number", context_hint="telefono cellulare")
    assert res is not None
    assert res.answer == "+39 333 1234567"
    assert res.confidence > 0.6


def test_clear(kb: KnowledgeBase) -> None:
    kb.save("city", "Roma")
    assert kb.get_stats().total_patterns == 1
    kb.clear()
    assert kb.get_stats().total_patterns == 0


def test_stats_cost_saved_increments(kb: KnowledgeBase) -> None:
    kb.save("x", "y")
    for _ in range(5):
        kb._touch("x")
    s = kb.get_stats()
    assert s.cost_saved_usd > 0
