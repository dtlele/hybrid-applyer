"""Per-day action quota tracker (anti-detection).

Writes to a small JSON file in data/. Resets at midnight (local tz).
"""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from threading import Lock

from src.core.config import get_settings
from src.core.exceptions import QuotaExceeded

_LOCK = Lock()
_QUOTA_FILE = Path("./data/.daily_quota.json")


def _load() -> dict:
    if not _QUOTA_FILE.exists():
        return {"date": "", "count": 0, "per_source": {}}
    return json.loads(_QUOTA_FILE.read_text(encoding="utf-8"))


def _save(data: dict) -> None:
    _QUOTA_FILE.parent.mkdir(parents=True, exist_ok=True)
    _QUOTA_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _today() -> str:
    return date.today().isoformat()


def consumed(source: str | None = None) -> int:
    """Total (or per-source) actions today."""
    d = _load()
    if d["date"] != _today():
        return 0
    if source:
        return d.get("per_source", {}).get(source, 0)
    return d["count"]


def can_take(source: str | None = None) -> bool:
    """True if we have budget left today."""
    s = get_settings()
    if source:
        return consumed(source) < s.max_per_source_per_day
    return consumed() < s.daily_quota


def take(source: str) -> None:
    """Increment counters. Raises QuotaExceeded if cap hit."""
    s = get_settings()
    with _LOCK:
        d = _load()
        if d["date"] != _today():
            d = {"date": _today(), "count": 0, "per_source": {}}
        d["count"] = d.get("count", 0) + 1
        d.setdefault("per_source", {})
        d["per_source"][source] = d["per_source"].get(source, 0) + 1
        _save(d)
        if d["count"] > s.daily_quota:
            raise QuotaExceeded(f"Daily global quota exceeded ({d['count']}/{s.daily_quota})")
        if d["per_source"][source] > s.max_per_source_per_day:
            raise QuotaExceeded(
                f"Daily per-source quota for {source} exceeded "
                f"({d['per_source'][source]}/{s.max_per_source_per_day})"
            )


def reset_daily_quota() -> None:
    """Wipe the counter (admin only)."""
    with _LOCK:
        if _QUOTA_FILE.exists():
            _QUOTA_FILE.unlink()
