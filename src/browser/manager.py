"""Browser manager — persistent Chrome profile + stealth + safe helpers."""

from __future__ import annotations

import asyncio
import random
from pathlib import Path
from typing import Any

from patchright.async_api import BrowserContext, Page, async_playwright

from src.core.config import get_settings
from src.core.exceptions import BrowserError
from src.core.logger import get_logger

log = get_logger("browser.manager")


class BrowserManager:
    """Async context manager wrapping a stealth-patched Chromium session."""

    def __init__(self, profile_name: str = "default") -> None:
        self.settings = get_settings()
        self.profile_name = profile_name

        # Allow override via env var or settings: point the browser at an
        # existing Chrome/Edge profile (e.g. your logged-in LinkedIn session).
        # This avoids the DPAPI cookie-decryption problem when copying
        # Network/Cookies from Chrome to a separate Patchright profile.
        import os
        override = (
            os.environ.get("HYBRID_CHROME_USER_DATA_DIR", "").strip()
            or getattr(self.settings, "chrome_user_data_dir", "")
        )
        if override:
            self.profile_dir = Path(override)
            log.info("browser.using_external_profile", profile=profile_name, dir=str(self.profile_dir))
        else:
            self.profile_dir = Path(f"./data/chrome_profiles/{profile_name}")
        self.profile_dir.mkdir(parents=True, exist_ok=True)

        self._playwright = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self._stealth_applied = False

    async def __aenter__(self) -> "BrowserManager":
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    async def start(self) -> None:
        """Launch Chromium with persistent profile + stealth."""
        if self._context:
            return
        try:
            self._playwright = await async_playwright().start()
            launch_kwargs: dict[str, Any] = {
                "user_data_dir": str(self.profile_dir),
                "headless": self.settings.headless,
                "viewport": {
                    "width": self.settings.viewport_width,
                    "height": self.settings.viewport_height,
                },
                "locale": self.settings.browser_locale,
                "timezone_id": self.settings.browser_timezone,
                "color_scheme": "light",
                "args": [
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                ],
            }
            if self.settings.user_agent:
                launch_kwargs["user_agent"] = self.settings.user_agent

            # Allow pointing at an existing Chrome installation. Critical for
            # reusing a logged-in LinkedIn session, because the Chromium
            # download that ships with Patchright can't decrypt Chrome's
            # DPAPI-encrypted cookies. Using chrome.exe directly shares the
            # keychain. You can also force this via env CHROME_EXECUTABLE_PATH.
            import os
            chrome_exe = (
                os.environ.get("CHROME_EXECUTABLE_PATH", "").strip()
                or getattr(self.settings, "chrome_executable_path", "").strip()
            )
            if chrome_exe and Path(chrome_exe).exists():
                launch_kwargs["executable_path"] = chrome_exe
                log.info(f"browser.using_chrome_executable path={chrome_exe}")
            elif chrome_exe:
                log.info(f"browser.chrome_executable_not_found path={chrome_exe}")

            self._context = await self._playwright.chromium.launch_persistent_context(**launch_kwargs)

            if self._context.pages:
                self._page = self._context.pages[0]
            else:
                self._page = await self._context.new_page()

            await self._apply_stealth()
            log.info("browser.started", profile=self.profile_name, headless=self.settings.headless)

        except Exception as exc:
            log.exception("browser.start_failed", error=str(exc))
            raise BrowserError(f"Failed to start browser: {exc}") from exc

    async def close(self) -> None:
        """Close context + playwright (keeps profile on disk for next session)."""
        try:
            if self._context:
                await self._context.close()
            if self._playwright:
                await self._playwright.stop()
        finally:
            self._context = None
            self._page = None
            self._playwright = None
            log.info("browser.closed")

    @property
    def page(self) -> Page:
        if not self._page:
            raise BrowserError("Browser not started — use `async with BrowserManager():`")
        return self._page

    @property
    def context(self) -> BrowserContext:
        if not self._context:
            raise BrowserError("Browser not started")
        return self._context

    # ------------------------------------------------------------------ stealth

    async def _apply_stealth(self) -> None:
        """Apply Patchright stealth patches.

        Patchright is a stealth-patched Playwright fork — it already removes
        navigator.webdriver, blocks CDP leaks, and patches canvas/WebGL.
        We add a few extra layers.
        """
        if self._stealth_applied:
            return
        await self._page.add_init_script(
            """
            // Patchright already covers most vectors. Extra hardening:
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            Object.defineProperty(navigator, 'languages', {
                get: () => ['it-IT', 'it', 'en-US', 'en']
            });
            Object.defineProperty(navigator, 'plugins', {
                get: () => [1, 2, 3, 4, 5]
            });
            window.chrome = { runtime: {} };
            """
        )
        self._stealth_applied = True
        log.debug("browser.stealth_applied")

    # ----------------------------------------------------------------- utilities

    async def random_delay(self, min_s: float | None = None, max_s: float | None = None) -> None:
        """Jittered sleep — anti-detection."""
        lo = min_s or self.settings.min_delay_sec
        hi = max_s or self.settings.max_delay_sec
        await asyncio.sleep(random.uniform(lo, hi))

    async def safe_click(self, selector: str, *, timeout_ms: int = 8000) -> bool:
        try:
            await self.page.wait_for_selector(selector, timeout=timeout_ms, state="visible")
            await self.page.click(selector)
            await self.random_delay(0.5, 1.5)
            return True
        except Exception as exc:
            log.warning("browser.safe_click_failed", selector=selector, error=str(exc))
            return False

    async def safe_fill(self, selector: str, value: str, *, timeout_ms: int = 8000) -> bool:
        try:
            await self.page.wait_for_selector(selector, timeout=timeout_ms, state="visible")
            await self.page.fill(selector, value)
            await self.random_delay(0.5, 1.5)
            return True
        except Exception as exc:
            log.warning("browser.safe_fill_failed", selector=selector, error=str(exc))
            return False

    async def safe_select(self, selector: str, label_or_value: str, *, timeout_ms: int = 8000) -> bool:
        try:
            await self.page.wait_for_selector(selector, timeout=timeout_ms, state="visible")
            # Try by label first, then by value
            try:
                await self.page.select_option(selector, label=label_or_value, timeout=2000)
            except Exception:
                await self.page.select_option(selector, value=label_or_value, timeout=2000)
            await self.random_delay(0.5, 1.5)
            return True
        except Exception as exc:
            log.warning("browser.safe_select_failed", selector=selector, error=str(exc))
            return False

    async def get_page_html(self, container_selector: str | None = None) -> str:
        """Return the inner HTML of `container_selector` (or whole page)."""
        return await self.page.evaluate(
            """(sel) => {
                const root = sel ? document.querySelector(sel) : document.body;
                return root ? root.innerHTML : '';
            }""",
            container_selector,
        )

    async def get_page_screenshot_b64(self, *, full_page: bool = False) -> str:
        import base64

        png = await self.page.screenshot(full_page=full_page)
        return base64.b64encode(png).decode("ascii")
