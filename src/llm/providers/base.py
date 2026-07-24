"""Base class for LLM providers. Concrete providers live in sibling files."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class ProviderResult:
    text: str
    model: str
    tokens_in: int
    tokens_out: int
    cost_usd: float
    latency_ms: int


class BaseProvider(ABC):
    """All providers expose the same `complete()` interface."""

    name: str = "base"
    cost_in_per_m: float = 0.0
    cost_out_per_m: float = 0.0

    @abstractmethod
    async def complete(
        self,
        prompt: str,
        *,
        json_mode: bool = False,
        image_b64: str | None = None,
        model: str | None = None,
    ) -> ProviderResult:
        """Send a prompt, return the answer + token usage."""
        raise NotImplementedError
