#!/usr/bin/env python3
"""Smoke test: open the hybrid-applyer browser, navigate to LinkedIn,
and report whether the session is recognized as logged-in.

Run:  python scripts/smoke_test_browser.py [--headless]

Does NOT use the LLM cascade — only the BrowserManager.
This is the right thing to run BEFORE configuring API keys, just to
verify the browser + LinkedIn login work end-to-end.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

# Make src/ importable
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from src.browser.manager import BrowserManager
from src.core.config import get_settings
from src.core.logger import configure_logging, get_logger

log = get_logger("smoke_test")


async def is_linkedin_logged_in(page) -> tuple[bool, str]:
    """Returns (logged_in, evidence)."""
    url = page.url
    title = await page.title()
    if "authwall" in url or "uas/login" in url or "signup" in url:
        return False, f"redirected to auth page: {url}"

    # Look for the global nav (only present when logged in)
    for sel in [
        ".global-nav",
        "nav.global-nav",
        "[data-test-global-nav]",
        ".feed-identity-module",
        ".scaffold-layout__sidebar",
        "input[placeholder*='Search']",
    ]:
        try:
            elem = await page.query_selector(sel)
            if elem:
                return True, f"global nav found ({sel}) — title: {title!r}"
        except Exception:
            continue

    # Check the body text for "Sign in" button (logged-out state)
    body_text = await page.evaluate("() => document.body.innerText || ''")
    if "Sign in" in body_text and "Join now" in body_text:
        return False, "page shows Sign in + Join now — not logged in"
    if "Welcome back" in body_text or "Feed" in title:
        return True, f"welcome/feed detected — title: {title!r}"

    return False, f"ambiguous — title: {title!r}, url: {url}"


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--headless", action="store_true", help="run headless")
    parser.add_argument(
        "--profile",
        default="default",
        help="hybrid-applyer profile name (default: 'default')",
    )
    args = parser.parse_args()

    # Force headless on/off for this test
    s = get_settings()
    object.__setattr__(s, "headless", args.headless)
    configure_logging(level="INFO", quiet=False)

    bm = BrowserManager(profile_name=args.profile)
    try:
        log.info("smoke.start", profile=args.profile, headless=args.headless)
        await bm.start()

        log.info("smoke.navigate", url="https://www.linkedin.com/feed/")
        try:
            await bm.page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded", timeout=20_000)
        except Exception as exc:
            log.warning("smoke.nav_failed", error=str(exc))
            # Try the homepage instead
            await bm.page.goto("https://www.linkedin.com/", wait_until="domcontentloaded", timeout=20_000)

        await bm.random_delay(2, 4)
        logged_in, evidence = await is_linkedin_logged_in(bm.page)

        print()
        print("=" * 60)
        if logged_in:
            print("✅ LinkedIn LOGGED IN")
        else:
            print("❌ LinkedIn NOT logged in")
        print(f"   Evidence: {evidence}")
        print(f"   URL:      {bm.page.url}")
        print(f"   Title:    {await bm.page.title()!r}")
        print("=" * 60)
        print()

        if not logged_in and not args.headless:
            print("💡 The browser is left open. Log in manually, then re-run")
            print("   this script — the session will be saved to data/chrome_profiles/")
            print("   and the next run will be logged in automatically.")
            print()
            print("Press Ctrl+C in this terminal to close the browser when done.")
            try:
                # Block forever so user can interact
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                pass

        return 0 if logged_in else 2

    finally:
        if logged_in_local := (args.headless or "auto"):
            # Only close automatically if we got a definitive answer
            await bm.close()


if __name__ == "__main__":
    rc = asyncio.run(main())
    sys.exit(rc)
