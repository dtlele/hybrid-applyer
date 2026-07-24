"""Shared pytest fixtures."""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path
from typing import Iterator

import pytest


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Redirect all data paths to a temp dir for every test."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()
    (tmp_path / "logs").mkdir()
    (tmp_path / "data" / "chrome_profiles").mkdir()
    yield tmp_path


@pytest.fixture
def sample_profile() -> dict:
    return {
        "first_name": "Mauro",
        "last_name": "Lo Presti",
        "email": "mauro@example.com",
        "phone": "+39 333 1234567",
        "linkedin_url": "https://linkedin.com/in/mauro",
        "github_url": "https://github.com/dtlele",
        "city": "Roma",
        "country": "Italia",
        "years_experience": 6,
        "skills_short": "Python, Playwright, QA Automation, SQL",
        "desired_role": "Senior QA Automation Engineer",
        "availability": "Immediata",
        "salary_expectation": "45-55k EUR",
        "work_authorization": "Cittadino UE",
    }


@pytest.fixture
def mock_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Override env vars so Settings() loads cleanly without a real .env."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key-do-not-use")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123456")
    monkeypatch.setenv("SKIP_ENV_VALIDATION", "true")
    monkeypatch.setenv("LOG_LEVEL", "WARNING")


@pytest.fixture
def reset_kb_cache() -> Iterator[None]:
    """Reset the lru_cache on get_settings/get_cascade between tests."""
    from src.core.config import get_settings
    from src.llm.cascade import get_cascade

    get_settings.cache_clear()
    get_cascade.cache_clear()
    yield
    get_settings.cache_clear()
    get_cascade.cache_clear()
