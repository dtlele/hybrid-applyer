"""Excel output of all applications."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from openpyxl import Workbook, load_workbook

from src.core.config import get_settings


def export_to_excel(output_path: str | None = None) -> Path:
    """Dump the entire `applications` table to an Excel file."""
    s = get_settings()
    out = Path(output_path or s.excel_output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    db = s.tracker_db_path
    if not Path(db).exists():
        # Create an empty file with just headers
        wb = Workbook()
        ws = wb.active
        ws.title = "Applications"
        ws.append(
            [
                "Timestamp",
                "Date",
                "Source",
                "Title",
                "Company",
                "Location",
                "URL",
                "Outcome",
                "Reason",
                "Score",
                "LLM Cost USD",
                "KB Hit",
            ]
        )
        wb.save(out)
        return out

    conn = sqlite3.connect(db)
    try:
        cur = conn.execute(
            "SELECT ts, date, source, title, company, location, url, outcome, reason, decision_score, llm_cost_usd, kb_hit FROM applications ORDER BY ts DESC"
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    wb = load_workbook(out) if out.exists() else Workbook()
    ws = wb.active
    ws.title = "Applications"
    ws.delete_rows(1, ws.max_row)
    ws.append(
        [
            "Timestamp",
            "Date",
            "Source",
            "Title",
            "Company",
            "Location",
            "URL",
            "Outcome",
            "Reason",
            "Score",
            "LLM Cost USD",
            "KB Hit",
        ]
    )
    for r in rows:
        ws.append(list(r))
    wb.save(out)
    return out
