"""Knowledge base — SQLite-backed pattern cache.

Stores (label, answer, tier_used, confidence, hits, last_used).
Lookup order:
  1) exact match on lowercased label
  2) fuzzy match via rapidfuzz (>= 0.7 confidence)
  3) embedding similarity (TODO: future)
"""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from src.core.config import get_settings
from src.core.logger import get_logger

log = get_logger("knowledge.base")


@dataclass
class KBEntry:
    label: str
    answer: str
    tier: str
    confidence: float
    hits: int = 0
    last_used_ts: float = 0.0


@dataclass
class KBStats:
    total_patterns: int = 0
    field_hits: int = 0
    question_hits: int = 0
    selector_hits: int = 0
    cost_saved_usd: float = 0.0
    last_updated_iso: str = ""


class KnowledgeBase:
    def __init__(self, db_path: str | None = None) -> None:
        s = get_settings()
        self.db_path = db_path or s.kb_db_path
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self._stats = KBStats()
        self._load_stats()

    # ----------------------------------------------------------------- schema

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.db_path)
        c.row_factory = sqlite3.Row
        return c

    def _init_schema(self) -> None:
        with self._conn() as c:
            c.execute(
                """
                CREATE TABLE IF NOT EXISTS patterns (
                    label TEXT PRIMARY KEY,
                    answer TEXT NOT NULL,
                    tier TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    hits INTEGER NOT NULL DEFAULT 0,
                    last_used_ts REAL NOT NULL DEFAULT 0,
                    created_ts REAL NOT NULL DEFAULT 0
                )
                """
            )
            c.execute(
                "CREATE INDEX IF NOT EXISTS idx_patterns_hits ON patterns(hits DESC)"
            )
            c.execute(
                """
                CREATE TABLE IF NOT EXISTS stats (
                    key TEXT PRIMARY KEY,
                    value REAL NOT NULL
                )
                """
            )

    def _load_stats(self) -> None:
        with self._conn() as c:
            row = c.execute("SELECT COUNT(*) AS n FROM patterns").fetchone()
            self._stats.total_patterns = row["n"] if row else 0
            for k, attr in [
                ("field_hits", "field_hits"),
                ("question_hits", "question_hits"),
                ("selector_hits", "selector_hits"),
                ("cost_saved_usd", "cost_saved_usd"),
            ]:
                row = c.execute("SELECT value FROM stats WHERE key=?", (k,)).fetchone()
                if row:
                    setattr(self._stats, attr, row["value"])

    # ----------------------------------------------------------------- API

    def get_exact(self, label: str) -> Optional[str]:
        with self._conn() as c:
            row = c.execute(
                "SELECT answer, hits FROM patterns WHERE label=?", (label.lower(),)
            ).fetchone()
        if row and row["hits"] >= get_settings().kb_auto_accept_threshold:
            self._touch(label.lower())
            return row["answer"]
        return None

    def find_similar(self, prompt: str, *, context_hint: str | None = None) -> Optional[KBEntry]:
        """Find a similar pattern via fuzzy match. Returns KBEntry with confidence."""
        try:
            from rapidfuzz import fuzz, process
        except ImportError:
            return None
        with self._conn() as c:
            rows = c.execute(
                "SELECT label, answer, tier, confidence, hits FROM patterns WHERE hits >= ?",
                (get_settings().kb_auto_accept_threshold,),
            ).fetchall()
        if not rows:
            return None
        choices = {r["label"]: r for r in rows}
        query = (context_hint or prompt).lower()
        match = process.extractOne(query, choices, scorer=fuzz.token_sort_ratio)
        if not match:
            return None
        label, score, _ = match
        if score < 70:
            return None
        row = choices[label]
        # Normalize: token_sort_ratio is 0-100 → confidence
        return KBEntry(
            label=label,
            answer=row["answer"],
            tier=row["tier"],
            confidence=score / 100.0,
            hits=row["hits"],
        )

    def save(
        self, label: str, answer: str, *, tier: str = "user", confidence: float = 1.0
    ) -> None:
        label = label.lower().strip()
        if not label or not answer:
            return
        now = time.time()
        with self._conn() as c:
            c.execute(
                """
                INSERT INTO patterns(label, answer, tier, confidence, hits, last_used_ts, created_ts)
                VALUES(?, ?, ?, ?, 0, ?, ?)
                ON CONFLICT(label) DO UPDATE SET
                    answer=excluded.answer,
                    tier=excluded.tier,
                    confidence=excluded.confidence,
                    last_used_ts=excluded.last_used_ts
                """,
                (label, answer, tier, confidence, now, now),
            )

    def maybe_save(
        self,
        *,
        prompt: str,
        answer: str,
        context_hint: str | None = None,
        tier: str = "haiku",
    ) -> None:
        """Save a (label, answer) pair for reuse. The label is either the context hint or a hash of the prompt."""
        label = (context_hint or prompt)[:200].lower().strip()
        if not answer:
            return
        self.save(label, answer, tier=tier, confidence=0.6)

    def confirm(self, label: str) -> None:
        """Mark a pattern as confirmed (user-approved) — bumps confidence."""
        label = label.lower()
        with self._conn() as c:
            c.execute(
                "UPDATE patterns SET confidence = MIN(confidence + 0.2, 1.0) WHERE label=?",
                (label,),
            )

    def _touch(self, label: str) -> None:
        with self._conn() as c:
            c.execute(
                "UPDATE patterns SET hits = hits + 1, last_used_ts = ? WHERE label=?",
                (time.time(), label),
            )
        # Bump cost saved counter
        saved = 0.005
        with self._conn() as c:
            c.execute(
                """
                INSERT INTO stats(key, value) VALUES('cost_saved_usd', ?)
                ON CONFLICT(key) DO UPDATE SET value = value + excluded.value
                """,
                (saved,),
            )

    def get_stats(self) -> KBStats:
        self._load_stats()
        return self._stats

    def clear(self) -> None:
        Path(self.db_path).unlink(missing_ok=True)
        self._init_schema()
        self._stats = KBStats()
