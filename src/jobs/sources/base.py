"""Base classes for job sources."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Job:
    """Unified job representation across all sources."""

    source: str  # "linkedin", "indeed", "internal:greenhouse", ...
    job_id: str
    title: str = ""
    company: str = ""
    location: str = ""
    description: str = ""
    url: str = ""
    posted_at: str = ""
    applicants: str = ""
    employment_type: str = ""
    experience_level: str = ""
    application_type: str = "easy_apply"  # easy_apply | external | internal_portal
    external_url: str | None = None
    salary: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class Decision:
    """LLM-driven decision about a job."""

    should_apply: bool
    score: int  # 0-10
    reason: str
    red_flags: list[str] = field(default_factory=list)
    tier: str = "haiku"
    cost_usd: float = 0.0


class JobSource(ABC):
    """Abstract base for job sources."""

    name: str = "base"

    @abstractmethod
    async def goto_search(self, *, keywords: str, location: str) -> bool: ...

    @abstractmethod
    async def click_job_at_index(self, idx: int) -> bool: ...

    @abstractmethod
    async def read_job_details(self) -> Job | None: ...

    @abstractmethod
    async def click_apply_button(self) -> bool: ...
