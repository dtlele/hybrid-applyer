"""Smart form filler — multi-step Easy Apply form with KB + cascade + Telegram."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from src.browser.manager import BrowserManager
from src.core.config import get_settings
from src.core.logger import get_logger
from src.knowledge.base import KnowledgeBase
from src.llm.cascade import LLMCascade, Tier
from src.profile.user_data import load_profile
from src.telegram.bot import TelegramBot

log = get_logger("form_filler")


@dataclass
class FillResult:
    success: bool
    notes: str = ""
    steps_completed: int = 0
    cost_usd: float = 0.0


class SmartFormFiller:
    """Drives a multi-step Easy Apply form."""

    MAX_STEPS = 8

    def __init__(self, browser: BrowserManager, kb: KnowledgeBase, cascade: LLMCascade) -> None:
        self.browser = browser
        self.kb = kb
        self.cascade = cascade

    async def fill_until_done(self, job: Any, telegram: TelegramBot) -> FillResult:
        """Iterate steps until the form is submitted or we give up."""
        cost = 0.0
        for step in range(self.MAX_STEPS):
            try:
                # 1) read the form
                fields = await self._read_modal_fields()
                if not fields:
                    # Maybe it's the success screen
                    done = await self.browser.safe_click('button:has-text("Done"), button:has-text("Fine")')
                    if done:
                        return FillResult(True, f"submitted in {step + 1} steps", step + 1, cost)
                    return FillResult(False, f"no_fields_at_step_{step + 1}", step, cost)

                # 2) fill each field (cascade + KB)
                profile = load_profile()
                for f in fields:
                    answer = await self._answer_field(f, profile, job)
                    await self._apply_answer(f, answer)

                cost += 0.001  # per-step amortized estimate

                # 3) click Next / Review / Submit
                submitted = await self._click_submit_button(job, telegram)
                if submitted:
                    # wait for success screen
                    await self.browser.random_delay(2, 4)
                    done = await self.browser.safe_click('button:has-text("Done"), button:has-text("Fine")')
                    return FillResult(True, f"submitted in {step + 1} steps", step + 1, cost)
                # otherwise: next step
                advanced = await self._click_next_button()
                if not advanced:
                    return FillResult(False, f"stuck_at_step_{step + 1}", step, cost)
                await self.browser.random_delay(1, 2)

            except Exception as exc:
                log.exception("form_filler.step_failed", step=step, error=str(exc))
                return FillResult(False, f"exception_at_step_{step + 1}: {exc}", step, cost)
        return FillResult(False, "max_steps_exceeded", self.MAX_STEPS, cost)

    # ----------------------------------------------------------------- internals

    async def _read_modal_fields(self) -> list[dict[str, Any]]:
        """Detect all form fields in the Easy Apply modal."""
        return await self.browser.page.evaluate(
            """() => {
                const root = document.querySelector('.jobs-easy-apply-modal, .artdeco-modal') || document;
                const fields = [];
                root.querySelectorAll('input, textarea, select').forEach((el, i) => {
                    let label = '';
                    const lab = el.labels && el.labels[0];
                    if (lab) label = lab.innerText.trim();
                    if (!label) {
                        const parent = el.closest('.fb-dash-form-element, .jobs-easy-apply-form-element, label');
                        if (parent) {
                            const lblEl = parent.querySelector('label, .fb-dash-form-element__label, .artdeco-form-item__label');
                            if (lblEl) label = lblEl.innerText.trim();
                        }
                    }
                    if (!label) label = el.placeholder || el.name || el.id || `field_${i}`;
                    fields.push({
                        idx: i,
                        tag: el.tagName.toLowerCase(),
                        type: el.type || 'text',
                        name: el.name || '',
                        id: el.id || '',
                        label: label,
                        required: el.required || el.getAttribute('aria-required') === 'true',
                        options: el.tagName.toLowerCase() === 'select'
                            ? Array.from(el.options).map(o => ({text: o.text.trim(), value: o.value}))
                            : [],
                        current_value: el.value || '',
                    });
                });
                return fields;
            }"""
        )

    async def _answer_field(
        self, field: dict[str, Any], profile: Any, job: Any
    ) -> dict[str, Any]:
        """Use KB then cascade to answer one field."""
        label = field.get("label", "").lower()

        # Tier 0: knowledge base (exact label match)
        cached = self.kb.get_exact(label)
        if cached:
            return {"value": cached, "source": "kb", "confidence": 1.0}

        # Tier 0b: profile default
        profile_answer = self._match_profile(label, profile)
        if profile_answer:
            return {"value": profile_answer, "source": "profile", "confidence": 0.9}

        # Tier 1-3: cascade
        prompt = f"""Answer this form field based on the user profile and job.

FIELD:
- Label: {field.get('label', '')}
- Type: {field.get('type', 'text')}
- Options: {json.dumps(field.get('options', []))[:500]}
- Required: {field.get('required', False)}

USER PROFILE (JSON):
{json.dumps(profile.model_dump(mode='json'), default=str)[:2000]}

JOB:
- Title: {getattr(job, 'title', '')}
- Company: {getattr(job, 'company', '')}

Respond ONLY in JSON: {{"value": "...", "confidence": "high|medium|low"}}
"""
        try:
            r = await self.cascade.query(prompt, json_mode=True, max_tier=Tier.HAIKU)
            data = json.loads(r.text)
            # Cache it for next time
            self.kb.save(label, data.get("value", ""), tier=r.tier.value, confidence=0.6)
            return {"value": data.get("value", ""), "source": r.tier.value, "confidence": data.get("confidence", "low")}
        except Exception as exc:
            log.warning("form_filler.cascade_failed", field=label, error=str(exc))
            return {"value": "", "source": "failed", "confidence": "low"}

    def _match_profile(self, label: str, profile: Any) -> str | None:
        """Heuristic match of a field label to a profile field."""
        rules = [
            (("email", "e-mail"), profile.email),
            (("phone", "telefono", "cellulare"), profile.phone),
            (("name", "nome"), profile.first_name),
            (("cognome", "surname", "last name"), profile.last_name),
            (("city", "città", "location"), profile.city),
            (("linkedin",), profile.linkedin_url),
            (("github",), profile.github_url),
            (("portfolio", "sito"), profile.portfolio_url),
            (("anni", "years of experience", "esperienza"), str(profile.years_experience)),
            (("competenze", "skills"), profile.skills_short),
            (("ruolo desiderato", "desired role"), profile.desired_role),
            (("disponibilità", "availability"), profile.availability),
            (("stipendio", "salary", "ral"), profile.salary_expectation),
            (("autorizzazione", "work authorization"), profile.work_authorization),
        ]
        for keys, value in rules:
            if any(k in label for k in keys) and value:
                return str(value)
        return None

    async def _apply_answer(self, field: dict[str, Any], answer: dict[str, Any]) -> None:
        value = answer.get("value")
        if not value:
            return
        selector = self._field_selector(field)
        if field.get("tag") == "select":
            await self.browser.safe_select(selector, value)
        elif field.get("type") == "checkbox":
            # Check if "yes" in value
            await self.browser.safe_click(selector)
        elif field.get("type") in ("radio",):
            await self.browser.safe_click(selector)
        else:
            await self.browser.safe_fill(selector, str(value))

    def _field_selector(self, field: dict[str, Any]) -> str:
        # Prefer ID, then name, then a generic one
        if field.get("id"):
            return f'#{field["id"]}'
        if field.get("name"):
            return f'[name="{field["name"]}"]'
        return f'.jobs-easy-apply-modal [data-idx="{field["idx"]}"]'

    async def _click_next_button(self) -> bool:
        for sel in [
            "button[data-easy-apply-next-button]",
            'button[aria-label*="Next"]',
            'button[aria-label*="Avanti"]',
            'button[aria-label*="Continue"]',
            'button:has-text("Next")',
            'button:has-text("Avanti")',
            'button:has-text("Continue")',
        ]:
            if await self.browser.safe_click(sel, timeout_ms=2000):
                return True
        return False

    async def _click_submit_button(self, job: Any, telegram: TelegramBot) -> bool:
        # In hybrid mode, ask Telegram first
        if get_settings().mode == "hybrid":
            ok = await telegram.ask_submit_approval(job)
            if not ok:
                return False
        for sel in [
            'button[aria-label*="Submit"]',
            'button:has-text("Submit application")',
            'button:has-text("Invia candidatura")',
        ]:
            if await self.browser.safe_click(sel, timeout_ms=2000):
                return True
        return False
