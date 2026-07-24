"""Structured logging via structlog.

Output: human-readable in console (color), JSON in files.
Use `configure_logging()` once at startup, then `get_logger(__name__)` everywhere.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any

import structlog

from src.core.config import get_settings


def configure_logging(level: str | None = None, quiet: bool = False) -> None:
    """Initialise structlog + stdlib logging. Call once at app startup."""
    settings = get_settings()
    log_level = level or settings.log_level
    if quiet:
        log_level = "WARNING"

    # Console: human-readable, colored
    console_renderer = structlog.dev.ConsoleRenderer(
        colors=True,
        event_key="event",
        timestamp_key="ts",
    )

    # File: JSON for post-mortem analysis
    log_path = Path("./logs/hybrid-applyer.jsonl")
    log_path.parent.mkdir(parents=True, exist_ok=True)

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True, key="ts"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            structlog.processors.KeyValueRenderer(
                key_order=["event", "ts", "level"], drop_missing=True
            ),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, log_level.upper(), logging.INFO)
        ),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
        cache_logger_on_first_use=True,
    )

    # File logger: JSON
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setLevel(log_level.upper())
    file_formatter = structlog.stdlib.ProcessorFormatter(
        processor=structlog.processors.JSONRenderer(),
    )
    file_handler.setFormatter(file_formatter)

    root = logging.getLogger()
    root.handlers = [file_handler]
    root.setLevel(log_level.upper())


def get_logger(name: str | None = None) -> Any:
    """Get a structlog logger. Bind a name once if you want per-module logs."""
    if name:
        return structlog.get_logger(name)
    return structlog.get_logger()
