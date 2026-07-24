"""Custom exception hierarchy."""


class HybridApplyerError(Exception):
    """Base exception for the app."""


class ConfigError(HybridApplyerError):
    """Configuration invalid or missing."""


class BrowserError(HybridApplyerError):
    """Playwright/Patchright related failure."""


class DetectionError(BrowserError):
    """LinkedIn (or other source) detected automation."""


class LLMError(HybridApplyerError):
    """All cascade tiers failed."""


class AllProvidersFailed(LLMError):
    """Cascade exhausted, no provider answered."""


class TelegramError(HybridApplyerError):
    """Telegram bot failure."""


class KnowledgeBaseError(HybridApplyerError):
    """KB read/write failure."""


class JobSourceError(HybridApplyerError):
    """Job source (LinkedIn, Indeed, etc.) failure."""


class QuotaExceeded(HybridApplyerError):
    """Daily quota exhausted."""


class FormFillingError(HybridApplyerError):
    """Form filling failure (selector missing, AI confused, etc.)."""
