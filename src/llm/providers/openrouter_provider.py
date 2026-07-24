"""OpenRouter provider — single key, many models."""

from __future__ import annotations

import time

from openai import AsyncOpenAI

from src.llm.providers.base import BaseProvider, ProviderResult


class OpenRouterProvider(BaseProvider):
    name = "openrouter"

    def __init__(self, api_key: str, base_url: str = "https://openrouter.ai/api/v1") -> None:
        self.client = AsyncOpenAI(api_key=api_key, base_url=base_url)

    async def complete(
        self,
        prompt: str,
        *,
        json_mode: bool = False,
        image_b64: str | None = None,
        model: str = "google/gemini-3-flash",
    ) -> ProviderResult:
        start = time.time()
        kwargs: dict = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
            "max_tokens": 2048,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        resp = await self.client.chat.completions.create(**kwargs)
        text = resp.choices[0].message.content or ""
        return ProviderResult(
            text=text,
            model=model,
            tokens_in=resp.usage.prompt_tokens,
            tokens_out=resp.usage.completion_tokens,
            cost_usd=0.0,  # tracked at cascade level
            latency_ms=int((time.time() - start) * 1000),
        )
