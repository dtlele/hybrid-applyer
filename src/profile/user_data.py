"""User profile data model + wizard + persistence."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

PROFILE_PATH = Path("./data/user_profile.json")


class Profile(BaseModel):
    """Single user profile."""

    first_name: str = ""
    last_name: str = ""
    email: str = ""
    phone: str = ""
    linkedin_url: str = ""
    github_url: str = ""
    portfolio_url: str = ""
    city: str = ""
    country: str = "Italia"
    years_experience: int = 0
    skills_short: str = ""  # comma-separated, used for form fields
    skills_full: str = ""  # multiline, used in cover letters
    desired_role: str = ""
    availability: str = "Immediata"
    salary_expectation: str = "Negoziabile"
    work_authorization: str = "Cittadino UE"
    notice_period: str = "0"
    languages: str = "Italiano (madre), Inglese (B2)"
    cover_letter_summary: str = ""  # 3-5 sentences
    cv_text: str = ""  # optional extracted CV text
    extra_questions: dict[str, str] = Field(default_factory=dict)  # common Q→A
    red_flags: list[str] = Field(default_factory=list)  # things to filter out


def load_profile() -> Profile:
    if PROFILE_PATH.exists():
        return Profile(**json.loads(PROFILE_PATH.read_text(encoding="utf-8")))
    return Profile()


def save_profile(profile: Profile) -> None:
    PROFILE_PATH.parent.mkdir(parents=True, exist_ok=True)
    PROFILE_PATH.write_text(profile.model_dump_json(indent=2), encoding="utf-8")


class ProfileWizard:
    """Interactive terminal wizard to set up the profile."""

    def __init__(self) -> None:
        self.profile = load_profile()

    def run_interactive(self) -> None:
        from rich.console import Console
        from rich.prompt import Prompt

        console = Console()
        console.print("[bold cyan]🧑 Hybrid Applyer — Profile Setup[/]")
        console.print("Press Enter to keep current value.\n")

        for field_name, field_info in Profile.model_fields.items():
            current = getattr(self.profile, field_name)
            if field_name in ("cv_text", "extra_questions", "red_flags"):
                continue
            value = Prompt.ask(
                f"[yellow]{field_name}[/] ({field_info.annotation})",
                default=str(current) if current else "",
            )
            if value:
                coerced = self._coerce(field_name, value)
                setattr(self.profile, field_name, coerced)

        save_profile(self.profile)
        console.print("\n[green]✅ Profile saved to[/]", str(PROFILE_PATH))

    def _coerce(self, field_name: str, value: str):
        field_info = Profile.model_fields[field_name]
        ann = str(field_info.annotation)
        if "int" in ann:
            try:
                return int(value)
            except ValueError:
                return 0
        return value
