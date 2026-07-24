"""Centralised settings via pydantic-settings.

Loaded from environment + .env file. All other modules import get_settings().
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All app settings, with type validation and .env loading."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Mode
    mode: Literal["hybrid", "headful", "headless", "dry"] = "hybrid"

    # Telegram
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    telegram_authorized_ids: str = ""

    # LLM — OpenRouter (primary)
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_app_url: str = "https://github.com/dtlele/hybrid-applyer"
    openrouter_app_name: str = "Hybrid-Applyer"

    # LLM — cascade model names
    haiku_model: str = "google/gemini-3-flash"
    smart_model: str = "deepseek/deepseek-v3.2"
    pro_model: str = "google/gemini-3.1-pro-preview"
    # Tier 4: MiniMax M2.5 (native multimodal text+image+audio+video, $0.30/$1.20, 197K ctx)
    # Same cost as M3 in our range (< 50K tokens), more stable (prod since Feb 2026).
    # M3 wins on context (1M) and SWE-bench Pro (59.0) but those don't help for
    # form screenshots.
    vision_model: str = "MiniMaxAI/MiniMax-M2.5"
    vision_fallback_model: str = "google/gemini-3.5-flash"
    # Optional: GLM-5V-Turbo for self-hosted vision (open weights, 200K ctx, MIT)
    vision_local_model: str = "zai-org/glm-5v-turbo"

    # LLM — direct provider keys (optional)
    groq_api_key: str = ""
    gemini_api_key: str = ""
    anthropic_api_key: str = ""
    deepseek_api_key: str = ""
    openai_api_key: str = ""

    # Browser
    headless: bool = False
    viewport_width: int = 1920
    viewport_height: int = 1080
    browser_locale: str = "it-IT"
    browser_timezone: str = "Europe/Rome"
    user_agent: str = ""
    min_delay_sec: float = 2.0
    max_delay_sec: float = 6.0
    daily_quota: int = 40
    # Override: use an existing Chrome profile as the browser data dir.
    # Useful for reusing a logged-in LinkedIn session. Empty = use our own
    # ./data/chrome_profiles/<profile_name>/. Can also be set via the
    # HYBRID_CHROME_USER_DATA_DIR environment variable.
    chrome_user_data_dir: str = ""
    # Path to a chrome.exe installation. Critical for reusing a logged-in
    # LinkedIn session (the bundled Chromium can't decrypt Chrome's
    # DPAPI cookies). Auto-detected on Windows. Set via env CHROME_EXECUTABLE_PATH.
    chrome_executable_path: str = ""

    # Job search
    default_keywords: str = "QA Automation Python"
    default_location: str = "Italia"
    max_jobs_per_session: int = 20
    enabled_sources: str = "linkedin,internal"
    linkedin_remote_filter: str = "Remote,Full Remote"
    skip_levels_above: str = "Senior"

    # Profile
    cv_path: str = "./data/cv.pdf"
    cover_letter_path: str = "./data/cover_letter.md"

    # Knowledge base
    kb_db_path: str = "./data/knowledge.sqlite"
    kb_auto_accept_threshold: int = 2

    # Output
    excel_output_path: str = "./data/jobs_results.xlsx"
    tracker_db_path: str = "./data/applications.sqlite"
    log_level: str = "INFO"

    # Scheduler
    schedule_cron: str = ""
    schedule_tz: str = "Europe/Rome"

    # Advanced
    skip_env_validation: bool = False
    verbose_reasoning: bool = False
    send_screenshots: bool = True
    max_per_source_per_day: int = 15

    @field_validator("enabled_sources")
    @classmethod
    def _validate_sources(cls, v: str) -> str:
        allowed = {"linkedin", "indeed", "infojobs", "internal", "greenhouse", "lever", "workday"}
        bad = [s.strip() for s in v.split(",") if s.strip() and s.strip() not in allowed]
        if bad:
            raise ValueError(f"Unknown job sources: {bad}. Allowed: {sorted(allowed)}")
        return v

    @property
    def source_list(self) -> list[str]:
        return [s.strip() for s in self.enabled_sources.split(",") if s.strip()]

    @property
    def authorized_chat_ids(self) -> list[str]:
        ids = [self.telegram_chat_id] if self.telegram_chat_id else []
        if self.telegram_authorized_ids:
            ids.extend(i.strip() for i in self.telegram_authorized_ids.split(",") if i.strip())
        return [i for i in ids if i]


@lru_cache
def get_settings() -> Settings:
    """Cached singleton — first call loads .env, subsequent calls return cache."""
    return Settings()
