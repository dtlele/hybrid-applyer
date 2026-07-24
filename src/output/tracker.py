"""SQLite-backed application tracker."""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.core.config import get_settings
from src.core.logger import get_logger
from src.jobs.sources.base import Job
from src.reasoning.agent import Outcome

log = get_logger("output.tracker")


@dataclass
class DailyStats:
    applied: int = 0
    failed: int = 0
    pending: int = 0
    llm_cost_usd: float = 0.0
    kb_hits: int = 0
    kb_cost_saved_usd: float = 0.0


class Tracker:
    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = db_path or get_settings().tracker_db_path
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_schema(self) -> None:
        with self._conn() as c:
            c.execute(
                """
                CREATE TABLE IF NOT EXISTS applications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    date TEXT NOT NULL,
                    session_id TEXT,
                    source TEXT,
                    job_id TEXT,
                    title TEXT,
                    company TEXT,
                    location TEXT,
                    url TEXT,
                    outcome TEXT,
                    reason TEXT,
                    decision_score INTEGER,
                    decision_reason TEXT,
                    llm_cost_usd REAL,
                    kb_hit INTEGER
                )
                """
            )
            c.execute(
                "CREATE INDEX IF NOT EXISTS idx_app_date ON applications(date)"
            )
            c.execute(
                "CREATE INDEX IF NOT EXISTS idx_app_outcome ON applications(outcome)"
            )

    def record(
        self,
        *,
        job: Job,
        outcome: Outcome,
        reason: str = "",
        decision_score: int | None = None,
        decision_reason: str | None = None,
        llm_cost_usd: float = 0.0,
        kb_hit: bool = False,
        session_id: str = "",
    ) -> None:
        now = time.time()
        date = time.strftime("%Y-%m-%d", time.localtime(now))
        with self._conn() as c:
            c.execute(
                """
                INSERT INTO applications(
                    ts, date, session_id, source, job_id, title, company, location, url,
                    outcome, reason, decision_score, decision_reason, llm_cost_usd, kb_hit
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    now,
                    date,
                    session_id,
                    job.source,
                    job.job_id,
                    job.title,
                    job.company,
                    job.location,
                    job.url,
                    outcome.value,
                    reason,
                    decision_score,
                    decision_reason,
                    llm_cost_usd,
                    1 if kb_hit else 0,
                ),
            )

    def get_daily_stats(self) -> DailyStats:
        today = time.strftime("%Y-%m-%d", time.localtime())
        with self._conn() as c:
            row = c.execute(
                """
                SELECT
                    SUM(CASE WHEN outcome='applied' THEN 1 ELSE 0 END) AS applied,
                    SUM(CASE WHEN outcome='failed' THEN 1 ELSE 0 END) AS failed,
                    SUM(CASE WHEN outcome='pending' THEN 1 ELSE 0 END) AS pending,
                    SUM(COALESCE(llm_cost_usd, 0)) AS cost,
                    SUM(kb_hit) AS kb
                FROM applications WHERE date=?
                """,
                (today,),
            ).fetchone()
        return DailyStats(
            applied=row["applied"] or 0,
            failed=row["failed"] or 0,
            pending=row["pending"] or 0,
            llm_cost_usd=float(row["cost"] or 0),
            kb_hits=int(row["kb"] or 0),
            kb_cost_saved_usd=int(row["kb"] or 0) * 0.005,
        )
