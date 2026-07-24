"""CV parser — extract text from PDF for knowledge-base seeding."""

from __future__ import annotations

from pathlib import Path


def extract_text_from_pdf(pdf_path: str | Path) -> str:
    """Return the full text of a PDF, all pages concatenated."""
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path))
    return "\n\n".join(page.extract_text() or "" for page in reader.pages)
