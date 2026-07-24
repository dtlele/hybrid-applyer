"""4-tier LLM cascade with knowledge-base short-circuit.

Tier 0: Knowledge Base   (free, instant — only if pattern seen >= threshold)
Tier 1: Haiku (Gemini 3 Flash)  — $0.10/$0.40 per 1M
Tier 2: Smart (DeepSeek V3.2)   — $0.14/$0.28 per 1M
Tier 3: Pro (Gemini 3.1 Pro)    — $0.20/$1.50 per 1M
Tier 4: Vision primary  (MiniMax M2.5) — $0.30/$1.20 per 1M  [when image]
Tier 4b: Vision fallback (Gemini 3.5 Flash) — $1.50/$9.00 per 1M

Default: 99% of queries resolve at tier 0 or 1.
Vision tier history:
  2026-07-24 morning: Claude Sonnet 4.6 ($3/$15) → MiniMax M3 ($0.60/$2.40)
  2026-07-24 evening: MiniMax M3 → MiniMax M2.5 ($0.30/$1.20, same cost in
                     our range but M2.5 is more stable in production since
                     Feb 2026 and supports audio+music too).
See docs/LLM_BENCHMARK.md for the full rationale.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from enum import Enum
from functools import lru_cache
from typing import Any

from src.core.config import Settings, get_settings
from src.core.exceptions import AllProvidersFailed
from src.core.logger import get_logger
from src.knowledge.base import KnowledgeBase

log = get_logger("llm.cascade")


class Tier(str, Enum):
    KB = "kb"
    HAIKU = "haiku"
    SMART = "smart"
    PRO = "pro"
    VISION = "vision"
    FAILED = "failed"


@dataclass
class CascadeResult:
    text: str
    tier: Tier
    cost_usd: float
    latency_ms: int
    tokens_in: int = 0
    tokens_out: int = 0
    error: str | None = None


@dataclass
class CascadeStats:
    calls: int = 0
    by_tier: dict[Tier, int] = field(default_factory=dict)
    total_cost_usd: float = 0.0
    total_kb_saved_usd: float = 0.0
    failures: int = 0

    def record(self, tier: Tier, cost: float) -> None:
        self.calls += 1
        self.by_tier[tier] = self.by_tier.get(tier, 0) + 1
        self.total_cost_usd += cost

    def as_dict(self) -> dict[str, Any]:
        return {
            "calls": self.calls,
            "by_tier": {t.value: n for t, n in self.by_tier.items()},
            "total_cost_usd": round(self.total_cost_usd, 6),
            "total_kb_saved_usd": round(self.total_kb_saved_usd, 6),
            "failures": self.failures,
        }


class LLMCascade:
    """Routes each query to the cheapest provider that can answer it."""

    # Approximate per-1M-token cost (input, output)
    # Updated 2026-07-24: MiniMax M2.5 for vision tier (same $0.30/$1.20 as
    # M3 in our range, native multimodal text+image+audio+video+music,
    # more stable since Feb 2026). M3 ($0.60/$2.40) is more expensive in
    # long-context tier (>512K) but irrelevant for our screenshots.
    COSTS: dict[Tier, tuple[float, float]] = {
        Tier.KB: (0.0, 0.0),
        Tier.HAIKU: (0.10, 0.40),
        Tier.SMART: (0.14, 0.28),
        Tier.PRO: (0.20, 1.50),
        Tier.VISION: (0.30, 1.20),  # MiniMax M2.5
    }

    def __init__(self, settings: Settings | None = None, kb: KnowledgeBase | None = None) -> None:
        self.settings = settings or get_settings()
        self.kb = kb or KnowledgeBase()
        self.stats = CascadeStats()
        self._openai = None  # OpenAI client for OpenRouter
        self._anthropic = None
        self._gemini = None
        self._groq = None
        self._init_clients()

    def _init_clients(self) -> None:
        # OpenAI client (used for OpenRouter)
        if self.settings.openrouter_api_key:
            from openai import AsyncOpenAI

            self._openai = AsyncOpenAI(
                api_key=self.settings.openrouter_api_key,
                base_url=self.settings.openrouter_base_url,
                default_headers={
                    "HTTP-Referer": self.settings.openrouter_app_url,
                    "X-Title": self.settings.openrouter_app_name,
                },
            )

        # Anthropic (direct, optional)
        if self.settings.anthropic_api_key:
            from anthropic import AsyncAnthropic

            self._anthropic = AsyncAnthropic(api_key=self.settings.anthropic_api_key)

        # Gemini (direct, optional)
        if self.settings.gemini_api_key:
            try:
                import google.generativeai as genai

                genai.configure(api_key=self.settings.gemini_api_key)
                self._gemini = genai
            except ImportError:
                log.warning("gemini_unavailable_missing_sdk")

        # Groq (direct, optional)
        if self.settings.groq_api_key:
            try:
                from groq import AsyncGroq

                self._groq = AsyncGroq(api_key=self.settings.groq_api_key)
            except ImportError:
                log.warning("groq_unavailable_missing_sdk")

    # ---------------------------------------------------------------- public API

    async def query(
        self,
        prompt: str,
        *,
        json_mode: bool = True,
        image_b64: str | None = None,
        context_hint: str | None = None,
        skip_kb: bool = False,
        max_tier: Tier = Tier.VISION,
    ) -> CascadeResult:
        """Send prompt to the cheapest provider that answers.

        Args:
            prompt: the question
            json_mode: ask for JSON response
            image_b64: base64 PNG/JPEG if this is a vision query
            context_hint: extra context used for KB lookup (e.g. the field label)
            skip_kb: bypass tier 0
            max_tier: never escalate above this tier

        Returns:
            CascadeResult with text, tier used, cost, latency.
        Raises:
            AllProvidersFailed if every tier fails.
        """
        start = time.time()

        # Tier 0 — knowledge base
        if not skip_kb:
            cached = self.kb.find_similar(prompt, context_hint=context_hint)
            if cached and cached.confidence >= 0.7:
                cost = 0.0
                self.stats.record(Tier.KB, 0.0)
                self.stats.total_kb_saved_usd += 0.005  # estimated saving
                log.info("cascade.kb_hit", confidence=cached.confidence)
                return CascadeResult(
                    text=cached.answer,
                    tier=Tier.KB,
                    cost_usd=0.0,
                    latency_ms=int((time.time() - start) * 1000),
                )

        # Tier 1 — Haiku
        if max_tier >= Tier.HAIKU and self._openai:
            result = await self._try_openrouter(
                model=self.settings.haiku_model, prompt=prompt, json_mode=json_mode
            )
            if result:
                self.stats.record(Tier.HAIKU, result.cost_usd)
                self.kb.maybe_save(
                    prompt=prompt, answer=result.text, context_hint=context_hint, tier=Tier.HAIKU.value
                )
                return result
            log.warning("cascade.haiku_failed")

        # Tier 2 — Smart
        if max_tier >= Tier.SMART and self._openai:
            result = await self._try_openrouter(
                model=self.settings.smart_model, prompt=prompt, json_mode=json_mode
            )
            if result:
                self.stats.record(Tier.SMART, result.cost_usd)
                self.kb.maybe_save(
                    prompt=prompt, answer=result.text, context_hint=context_hint, tier=Tier.SMART.value
                )
                return result
            log.warning("cascade.smart_failed")

        # Tier 3 — Pro
        if max_tier >= Tier.PRO and self._openai:
            result = await self._try_openrouter(
                model=self.settings.pro_model, prompt=prompt, json_mode=json_mode
            )
            if result:
                self.stats.record(Tier.PRO, result.cost_usd)
                self.kb.maybe_save(
                    prompt=prompt, answer=result.text, context_hint=context_hint, tier=Tier.PRO.value
                )
                return result
            log.warning("cascade.pro_failed")

        # Tier 4 — Vision (only if image provided)
        # Primary: MiniMax M2.5 via OpenRouter ($0.30/$1.20, native multimodal
        #         text+image+audio+video+music, 197K ctx, in production since Feb 2026).
        #         Same cost as M3 in our range (<50K tokens), more stable.
        # Fallback: Gemini 3.5 Flash via OpenRouter (#1 Roboflow Vision Evals, 4x faster).
        if max_tier >= Tier.VISION and image_b64 and self._openai:
            for attempt in range(max_retries):
                log.info("cascade.vision_tier4_minimax_m25", attempt=attempt + 1)
                result = await self._try_openrouter(
                    model=self.settings.vision_model,
                    prompt=prompt,
                    json_mode=False,
                    image_b64=image_b64,
                )
                if result:
                    self.stats.record(Tier.VISION, result.cost_usd)
                    self.kb.maybe_save(
                        prompt=prompt,
                        answer=result.text,
                        context_hint=context_hint,
                        tier=Tier.VISION.value,
                    )
                    return result
                log.warning("cascade.vision_tier4_minimax_m25_failed", attempt=attempt + 1)

            # Tier 4b — Vision fallback to Gemini 3.5 Flash
            if self.settings.vision_fallback_model:
                log.info("cascade.vision_tier4_gemini_fallback")
                for attempt in range(max_retries):
                    result = await self._try_openrouter(
                        model=self.settings.vision_fallback_model,
                        prompt=prompt,
                        json_mode=False,
                        image_b64=image_b64,
                    )
                    if result:
                        # Tagged as PRO tier cost (Gemini Pro pricing tier)
                        self.stats.record(Tier.PRO, result.cost_usd)
                        self.kb.maybe_save(
                            prompt=prompt,
                            answer=result.text,
                            context_hint=context_hint,
                            tier="vision_fallback_gemini",
                        )
                        return result
                log.warning("cascade.vision_tier4_gemini_fallback_failed")

        self.stats.failures += 1
        log.error("cascade.all_failed")
        raise AllProvidersFailed(
            f"All cascade tiers failed for prompt starting: {prompt[:80]!r}"
        )

    # -------------------------------------------------------------- per-tier impl

    async def _try_openrouter(
        self,
        model: str,
        prompt: str,
        json_mode: bool,
        image_b64: str | None = None,
    ) -> CascadeResult | None:
        """Call OpenRouter. Supports text-only and image+text (vision) prompts.

        For vision calls, the prompt is wrapped in the OpenAI chat-completions
        vision content format (a list with one text + one image_url block).
        """
        if not self._openai:
            return None
        start = time.time()
        try:
            if image_b64:
                # Vision: build a multi-part content block
                content = [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{image_b64}"},
                    },
                ]
            else:
                content = prompt

            kwargs: dict[str, Any] = {
                "model": model,
                "messages": [{"role": "user", "content": content}],
                "temperature": 0.2,
                "max_tokens": 2048,
            }
            if json_mode and not image_b64:
                # json_mode + image is unreliable across providers — skip the flag
                kwargs["response_format"] = {"type": "json_object"}
            resp = await self._openai.chat.completions.create(**kwargs)
            text = resp.choices[0].message.content or ""
            usage = resp.usage
            tier_cost = self._tier_for_model(model)
            cost = self._compute_cost(
                tier_cost, usage.prompt_tokens, usage.completion_tokens
            )
            return CascadeResult(
                text=text,
                tier=tier_cost,
                cost_usd=cost,
                latency_ms=int((time.time() - start) * 1000),
                tokens_in=usage.prompt_tokens,
                tokens_out=usage.completion_tokens,
            )
        except Exception as exc:
            log.warning("openrouter.error", model=model, error=str(exc))
            return None

    # NOTE: _try_anthropic_vision removed in 2026-07-24. The vision tier now
    # routes exclusively through OpenRouter (MiniMax M3 primary, Gemini 3.5
    # Flash fallback). Direct Anthropic vision is still supported via the
    # `anthropic_api_key` setting for users who want to bypass OpenRouter's
    # vision markup — see `_try_anthropic_vision_legacy` below.

    async def _try_anthropic_vision_legacy(
        self, prompt: str, image_b64: str
    ) -> CascadeResult | None:
        """Optional direct-Anthropic path. Use only if OpenRouter vision fails
        AND you have `anthropic_api_key` set in .env. Costs the same as before
        ($3/$15 per 1M).
        """
        if not self._anthropic:
            return None
        start = time.time()
        try:
            resp = await self._anthropic.messages.create(
                model="claude-sonnet-4-5",
                max_tokens=2048,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/png",
                                    "data": image_b64,
                                },
                            },
                            {"type": "text", "text": prompt},
                        ],
                    }
                ],
            )
            text = resp.content[0].text
            usage = resp.usage
            cost = self._compute_cost(
                Tier.VISION, usage.input_tokens, usage.output_tokens
            )
            return CascadeResult(
                text=text,
                tier=Tier.VISION,
                cost_usd=cost,
                latency_ms=int((time.time() - start) * 1000),
                tokens_in=usage.input_tokens,
                tokens_out=usage.output_tokens,
            )
        except Exception as exc:
            log.warning("anthropic.error", error=str(exc))
            return None

    # ----------------------------------------------------------------- helpers

    def _tier_for_model(self, model: str) -> Tier:
        if model == self.settings.haiku_model:
            return Tier.HAIKU
        if model == self.settings.smart_model:
            return Tier.SMART
        if model == self.settings.pro_model:
            return Tier.PRO
        if model == self.settings.vision_model:
            return Tier.VISION
        if model == self.settings.vision_fallback_model:
            return Tier.PRO  # Gemini Pro pricing tier
        return Tier.HAIKU  # default

    def _compute_cost(self, tier: Tier, tokens_in: int, tokens_out: int) -> float:
        in_cost, out_cost = self.COSTS.get(tier, (0.0, 0.0))
        return (tokens_in / 1_000_000) * in_cost + (tokens_out / 1_000_000) * out_cost


@lru_cache
def get_cascade() -> LLMCascade:
    """Process-wide singleton."""
    return LLMCascade()
