"""Page-state analyzer: uses the cascade to classify what's on screen.

Detects:
- Application modal open / closed
- Form step number
- Errors present
- CAPTCHA / challenge page
- Application success screen
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from src.browser.manager import BrowserManager
from src.core.logger import get_logger
from src.llm.cascade import LLMCascade, Tier

log = get_logger("reasoning.state_analyzer")


class StateKind(str, Enum):
    UNKNOWN = "unknown"
    SEARCH_RESULTS = "search_results"
    JOB_DETAIL = "job_detail"
    EASY_APPLY_MODAL = "easy_apply_modal"
    APPLICATION_FORM_STEP = "form_step"
    APPLICATION_SUBMITTED = "submitted"
    CAPTCHA = "captcha"
    LOGIN = "login"
    ERROR = "error"


@dataclass
class PageState:
    kind: StateKind = StateKind.UNKNOWN
    step_number: int | None = None
    fields_present: list[str] = field(default_factory=list)
    has_submit_button: bool = False
    has_error: bool = False
    error_text: str | None = None
    notes: str = ""


class StateAnalyzer:
    """Classifies page state via cheap DOM signals + (occasional) cascade."""

    def __init__(self, browser: BrowserManager, cascade: LLMCascade | None = None) -> None:
        self.browser = browser
        self.cascade = cascade

    async def analyze(self) -> PageState:
        # Fast path: pure DOM signals, no LLM
        state = await self._analyze_dom()
        if state.kind != StateKind.UNKNOWN:
            return state

        # Slow path: use cascade to classify (rare)
        if self.cascade:
            return await self._analyze_llm()
        return state

    async def _analyze_dom(self) -> PageState:
        result = await self.browser.page.evaluate(
            """() => {
                const has = (sel) => !!document.querySelector(sel);
                const text = (sel) => {
                    const el = document.querySelector(sel);
                    return el ? el.innerText.trim() : '';
                };
                const all = (sel) => Array.from(document.querySelectorAll(sel))
                    .map(e => e.innerText.trim()).filter(Boolean);

                return {
                    has_search_results: has('.jobs-search-results__list-item'),
                    has_job_title: has('.job-details-jobs-unified-top-card__job-title'),
                    has_easy_apply: has('button[aria-label*="Easy Apply"]'),
                    has_easy_apply_modal: has('.jobs-easy-apply-modal'),
                    has_form_inputs: has('.jobs-easy-apply-modal input, .jobs-easy-apply-modal textarea, .jobs-easy-apply-modal select'),
                    has_submit: has('button[aria-label*="Submit"], button:has-text("Invia")'),
                    has_done: has('button:has-text("Done")'),
                    has_captcha: has('iframe[src*="captcha"], .h-captcha, #captcha-invisible'),
                    has_login: has('input[name="session_key"], input[name="email-or-phone"]'),
                    has_error: has('[role="alert"]'),
                    error_text: text('[role="alert"]'),
                    modal_title: text('.jobs-easy-apply-modal h3, .jobs-easy-apply-modal h2'),
                    input_labels: all('.jobs-easy-apply-modal label, .jobs-easy-apply-modal .fb-dash-form-element__label')
                };
            }"""
        )

        if result.get("has_captcha"):
            return PageState(kind=StateKind.CAPTCHA)
        if result.get("has_login"):
            return PageState(kind=StateKind.LOGIN)
        if result.get("has_done"):
            return PageState(kind=StateKind.APPLICATION_SUBMITTED, notes="done_button_visible")
        if result.get("has_easy_apply_modal") and result.get("has_form_inputs"):
            return PageState(
                kind=StateKind.APPLICATION_FORM_STEP,
                fields_present=result.get("input_labels", []),
                has_submit_button=result.get("has_submit", False),
            )
        if result.get("has_easy_apply_modal"):
            return PageState(kind=StateKind.EASY_APPLY_MODAL)
        if result.get("has_job_title"):
            return PageState(kind=StateKind.JOB_DETAIL)
        if result.get("has_search_results"):
            return PageState(kind=StateKind.SEARCH_RESULTS)
        if result.get("has_error"):
            return PageState(kind=StateKind.ERROR, error_text=result.get("error_text"))
        return PageState(kind=StateKind.UNKNOWN)

    async def _analyze_llm(self) -> PageState:
        if not self.cascade:
            return PageState(kind=StateKind.UNKNOWN)
        try:
            html = await self.browser.get_page_html(container_selector="body")
            truncated = html[:5000]
            prompt = f"""Classify this LinkedIn job-search page. Respond JSON only.
{{
  "kind": "search_results|job_detail|easy_apply_modal|form_step|submitted|captcha|login|error|unknown",
  "notes": "short explanation"
}}
HTML (truncated):
{truncated}
"""
            r = await self.cascade.query(prompt, json_mode=True, max_tier=Tier.HAIKU)
            import json

            data = json.loads(r.text)
            return PageState(kind=StateKind(data.get("kind", "unknown")), notes=data.get("notes", ""))
        except Exception as exc:
            log.warning("state_analyzer.llm_failed", error=str(exc))
            return PageState(kind=StateKind.UNKNOWN)
