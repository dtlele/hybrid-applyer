"""Tests for daily quota tracker."""

from __future__ import annotations

import pytest

from src.core import quota
from src.core.exceptions import QuotaExceeded


def test_take_increments(isolated_data_dir, monkeypatch) -> None:
    monkeypatch.setenv("DAILY_QUOTA", "5")
    monkeypatch.setenv("MAX_PER_SOURCE_PER_DAY", "3")
    from src.core.config import get_settings
    get_settings.cache_clear()

    quota.take("linkedin")
    assert quota.consumed() == 1
    assert quota.consumed("linkedin") == 1


def test_quota_exceeded(isolated_data_dir, monkeypatch) -> None:
    monkeypatch.setenv("DAILY_QUOTA", "2")
    monkeypatch.setenv("MAX_PER_SOURCE_PER_DAY", "2")
    from src.core.config import get_settings
    get_settings.cache_clear()

    quota.take("linkedin")
    quota.take("linkedin")
    with pytest.raises(QuotaExceeded):
        quota.take("linkedin")


def test_can_take(isolated_data_dir, monkeypatch) -> None:
    monkeypatch.setenv("DAILY_QUOTA", "1")
    monkeypatch.setenv("MAX_PER_SOURCE_PER_DAY", "1")
    from src.core.config import get_settings
    get_settings.cache_clear()

    assert quota.can_take("linkedin") is True
    quota.take("linkedin")
    assert quota.can_take("linkedin") is False


def test_reset(isolated_data_dir, monkeypatch) -> None:
    monkeypatch.setenv("DAILY_QUOTA", "1")
    monkeypatch.setenv("MAX_PER_SOURCE_PER_DAY", "1")
    from src.core.config import get_settings
    get_settings.cache_clear()

    quota.take("linkedin")
    assert quota.consumed() == 1
    quota.reset_daily_quota()
    assert quota.consumed() == 0
