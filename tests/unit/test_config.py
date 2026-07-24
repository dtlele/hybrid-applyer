"""Tests for core config loading."""

from __future__ import annotations

import pytest

from src.core.config import get_settings


def test_default_settings_loaded(reset_kb_cache) -> None:
    s = get_settings()
    assert s.mode in ("hybrid", "headful", "headless", "dry")
    assert s.max_jobs_per_session > 0
    assert s.daily_quota > 0


def test_source_list_parsing(reset_kb_cache) -> None:
    s = get_settings()
    s.enabled_sources = "linkedin, internal ,  greenhouse"
    assert s.source_list == ["linkedin", "internal", "greenhouse"]


def test_invalid_source_raises(reset_kb_cache) -> None:
    s = get_settings()
    with pytest.raises(ValueError, match="Unknown job sources"):
        s.enabled_sources = "linkedin,bogus"


def test_authorized_chat_ids_includes_main(reset_kb_cache) -> None:
    s = get_settings()
    s.telegram_chat_id = "111"
    s.telegram_authorized_ids = "222, 333"
    assert "111" in s.authorized_chat_ids
    assert "222" in s.authorized_chat_ids
    assert "333" in s.authorized_chat_ids
