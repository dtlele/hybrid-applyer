"""Multi-profile support — different profiles for different job types."""

from __future__ import annotations

import json
from pathlib import Path

from src.profile.user_data import Profile, save_profile, load_profile

PROFILES_DIR = Path("./data/profiles")


class MultiProfile:
    """Manages multiple named profiles, e.g. 'qa-automation', 'data-scientist'."""

    def __init__(self) -> None:
        PROFILES_DIR.mkdir(parents=True, exist_ok=True)
        self._active: str = "default"

    def list(self) -> list[str]:
        return [p.stem for p in PROFILES_DIR.glob("*.json")]

    def get(self, name: str) -> Profile:
        path = PROFILES_DIR / f"{name}.json"
        if not path.exists():
            raise FileNotFoundError(f"Profile {name!r} not found")
        return Profile(**json.loads(path.read_text(encoding="utf-8")))

    def set_active(self, name: str) -> None:
        if name not in self.list():
            raise FileNotFoundError(f"Profile {name!r} not found")
        self._active = name

    @property
    def active(self) -> Profile:
        if self._active == "default":
            return load_profile()
        return self.get(self._active)
