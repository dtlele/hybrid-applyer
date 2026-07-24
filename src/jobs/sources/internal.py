"""Internal career-portal job source.

For company ATS systems (Greenhouse, Lever, Workday, SmartRecruiters) and
custom internal portals. Reads jobs from a JSON config of selectors.
"""

from __future__ import annotations

import json
from pathlib import Path

from src.browser.manager import BrowserManager
from src.core.logger import get_logger
from src.jobs.sources.base import Job

log = get_logger("jobs.internal")


class InternalSource:
    name = "internal"

    def __init__(self, browser: BrowserManager, config_path: str = "./config/internal_sources.json") -> None:
        self.browser = browser
        self.config_path = Path(config_path)
        self.config = self._load_config()
        self._current_portal: dict | None = None
        self._current_idx = 0

    def _load_config(self) -> dict:
        if not self.config_path.exists():
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            self.config_path.write_text(
                json.dumps(
                    {
                        "portals": [
                            {
                                "name": "example-greenhouse",
                                "base_url": "https://boards.greenhouse.io/example",
                                "type": "greenhouse",
                                "selectors": {
                                    "job_card": ".opening",
                                    "title": "a",
                                    "apply_button": "a",
                                },
                            }
                        ]
                    },
                    indent=2,
                )
            )
        return json.loads(self.config_path.read_text(encoding="utf-8"))

    def list_portals(self) -> list[str]:
        return [p["name"] for p in self.config.get("portals", [])]

    def set_portal(self, name: str) -> bool:
        for p in self.config.get("portals", []):
            if p["name"] == name:
                self._current_portal = p
                self._current_idx = 0
                return True
        return False

    async def goto_search(self, *, keywords: str, location: str) -> bool:
        if not self._current_portal:
            log.error("internal.no_portal_selected")
            return False
        url = self._current_portal["base_url"]
        try:
            await self.browser.page.goto(url, wait_until="domcontentloaded", timeout=20_000)
            await self.browser.random_delay(1, 2)
            return True
        except Exception as exc:
            log.error("internal.goto_failed", url=url, error=str(exc))
            return False

    async def click_job_at_index(self, idx: int) -> bool:
        if not self._current_portal:
            return False
        sel = self._current_portal["selectors"].get("job_card", ".opening")
        cards = await self.browser.page.query_selector_all(sel)
        if idx >= len(cards):
            return False
        try:
            await cards[idx].click()
            await self.browser.random_delay(1, 2)
            return True
        except Exception as exc:
            log.warning("internal.click_failed", error=str(exc))
            return False

    async def read_job_details(self) -> Job | None:
        if not self._current_portal:
            return None
        # Each ATS has its own selectors; here we do a generic best-effort
        try:
            data = await self.browser.page.evaluate(
                """() => ({
                    title: document.querySelector('h1, .app-title, .job-title')?.innerText.trim() || '',
                    company: document.title.split('-')[0].trim(),
                    description: document.querySelector('#content, .content, .job-description, main')?.innerText.slice(0, 5000) || '',
                    url: location.href,
                })"""
            )
            return Job(
                source=self.name,
                job_id=data.get("url", ""),
                title=data.get("title", ""),
                company=data.get("company", ""),
                description=data.get("description", ""),
                url=data.get("url", ""),
                application_type="internal_portal",
            )
        except Exception as exc:
            log.warning("internal.read_failed", error=str(exc))
            return None

    async def click_apply_button(self) -> bool:
        if not self._current_portal:
            return False
        sel = self._current_portal["selectors"].get("apply_button", "a")
        return await self.browser.safe_click(sel, timeout_ms=5000)
