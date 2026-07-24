"""LinkedIn job source — Playwright + Patchright."""

from __future__ import annotations

from urllib.parse import quote

from src.browser.manager import BrowserManager
from src.core.logger import get_logger
from src.jobs.sources.base import Job

log = get_logger("jobs.linkedin")


class LinkedInSource:
    name = "linkedin"

    def __init__(self, browser: BrowserManager) -> None:
        self.browser = browser

    async def goto_search(self, *, keywords: str, location: str) -> bool:
        url = (
            f"https://www.linkedin.com/jobs/search/?keywords={quote(keywords)}"
            f"&location={quote(location)}&f_AL=true"  # Easy Apply filter
        )
        try:
            await self.browser.page.goto(url, wait_until="domcontentloaded", timeout=20_000)
            await self.browser.random_delay(2, 4)
            # Wait for at least one job card or login form
            for sel in [
                ".jobs-search-results__list-item",
                "input[name='session_key']",  # login required
            ]:
                try:
                    await self.browser.page.wait_for_selector(sel, timeout=8000)
                    return True
                except Exception:
                    continue
            return False
        except Exception as exc:
            log.error("linkedin.goto_search_failed", error=str(exc))
            return False

    async def click_job_at_index(self, idx: int) -> bool:
        cards = await self.browser.page.query_selector_all(
            ".jobs-search-results__list-item, [data-occludable-job-id]"
        )
        if idx >= len(cards):
            log.warning("linkedin.index_out_of_range", wanted=idx, available=len(cards))
            return False
        try:
            await cards[idx].scroll_into_view_if_needed()
            await self.browser.random_delay(0.5, 1.2)
            await cards[idx].click()
            await self.browser.random_delay(1.5, 3)
            return True
        except Exception as exc:
            log.warning("linkedin.click_failed", idx=idx, error=str(exc))
            return False

    async def read_job_details(self) -> Job | None:
        try:
            data = await self.browser.page.evaluate(
                """() => {
                    const text = (sel) => {
                        const el = document.querySelector(sel);
                        return el ? el.innerText.trim() : '';
                    };
                    const url = location.href;
                    let jobId = '';
                    const m = url.match(/currentJobId=(\\d+)/);
                    if (m) jobId = m[1];
                    return {
                        title: text('.job-details-jobs-unified-top-card__job-title, h1.t-24'),
                        company: text('.job-details-jobs-unified-top-card__company-name, .jobs-unified-top-card__company-name'),
                        location: text('.job-details-jobs-unified-top-card__bullet, .jobs-unified-top-card__bullet'),
                        description: text('#job-details, .jobs-description__content'),
                        url: url,
                        jobId: jobId,
                    };
                }"""
            )
            if not data.get("title"):
                return None
            return Job(
                source=self.name,
                job_id=data.get("jobId", ""),
                title=data.get("title", ""),
                company=data.get("company", ""),
                location=data.get("location", ""),
                description=data.get("description", ""),
                url=data.get("url", ""),
                application_type="easy_apply",
            )
        except Exception as exc:
            log.warning("linkedin.read_failed", error=str(exc))
            return None

    async def click_apply_button(self) -> bool:
        return await self.browser.safe_click(
            'button[aria-label*="Easy Apply"], button[aria-label*="Candidatura semplice"]',
            timeout_ms=5000,
        )
