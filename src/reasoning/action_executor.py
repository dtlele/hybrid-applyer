"""Action executor: performs the actions decided by the reasoning agent."""

from __future__ import annotations

from src.browser.manager import BrowserManager
from src.core.logger import get_logger
from src.reasoning.state_analyzer import PageState, StateKind

log = get_logger("reasoning.action_executor")


class ActionExecutor:
    """Execute a single action: close modal, retry, recover, etc."""

    def __init__(self, browser: BrowserManager) -> None:
        self.browser = browser

    async def close_modal(self) -> bool:
        """Try 4 strategies to close the Easy Apply modal."""
        strategies = [
            'button[aria-label="Dismiss"]',
            ".artdeco-modal__dismiss",
            'button:has-text("Discard")',
            'button:has-text("Fine")',
        ]
        for sel in strategies:
            if await self.browser.safe_click(sel):
                log.info("action.modal_closed", strategy=sel)
                return True
        # Last resort: ESC key
        try:
            await self.browser.page.keyboard.press("Escape")
            return True
        except Exception:
            return False

    async def handle_state(self, state: PageState) -> str:
        """Take the appropriate action for a given page state."""
        if state.kind == StateKind.CAPTCHA:
            log.error("action.captcha_detected")
            return "captcha_pause"
        if state.kind == StateKind.ERROR:
            log.warning("action.error_state", error=state.error_text)
            return "skip"
        if state.kind == StateKind.APPLICATION_SUBMITTED:
            await self.close_modal()
            return "success"
        if state.kind == StateKind.UNKNOWN:
            log.warning("action.unknown_state")
            return "investigate"
        return "continue"
