#!/usr/bin/env python3
"""Smoke test: open the hybrid-applyer browser, navigate to LinkedIn,
and report whether the session is recognized as logged-in.

Run:  python scripts/smoke_test_browser.py [--headless]
      python scripts/smoke_test_browser.py --chrome-profile <path> --chrome-exe <path>

Does NOT use the LLM cascade -- only the BrowserManager.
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
                return True, f"global nav found ({sel}) -- title: {title!r}"
        except Exception:
            continue

    # Check the body text for "Sign in" button (logged-out state)
    try:
        body_text = await page.evaluate("() => document.body.innerText || ''")
    except Exception:
        body_text = ""
    if "Sign in" in body_text and "Join now" in body_text:
        return False, "page shows Sign in + Join now -- not logged in"
    if "Welcome back" in body_text or "Feed" in title or "Bacheca" in body_text:
        return True, f"welcome/feed detected -- title: {title!r}"

    return False, f"ambiguous -- title: {title!r}, url: {url}"


async def wait_for_login(bm, max_seconds: int = 120) -> tuple[bool, str]:
    """Poll every 5s for up to max_seconds. Returns (logged_in, evidence)."""
    print()
    print("Login manually in the browser window that just opened.")
    print("LinkedIn may have detected automation on the first request --")
    print("that's normal. Once you log in, the cookies will be saved to")
    print("your Chrome profile and the next run will be logged in automatically.")
    print()
    print(f"Polling every 5s for up to {max_seconds}s...")
    print()

    for i in range(0, max_seconds, 5):
        await asyncio.sleep(5)
        elapsed = i + 5
        try:
            await bm.page.goto(
                "https://www.linkedin.com/feed/",
                wait_until="domcontentloaded",
                timeout=15_000,
            )
            await bm.random_delay(1, 2)
            logged_in, evidence = await is_linkedin_logged_in(bm.page)
            status = "OK" if logged_in else "..."
            print(f"  [{elapsed:3d}s] {status} {evidence[:80]}")
            if logged_in:
                return True, evidence
        except Exception as exc:
            print(f"  [{elapsed:3d}s] nav error: {str(exc)[:80]}")
    return False, f"timed out after {max_seconds}s"


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--headless", action="store_true", help="run headless")
    parser.add_argument(
        "--profile",
        default="default",
        help="hybrid-applyer profile name (default: 'default')",
    )
    parser.add_argument(
        "--chrome-profile",
        default=None,
        help="Path to existing Chrome user_data_dir (skips the import step). "
             "Default: uses the env var HYBRID_CHROME_USER_DATA_DIR if set, "
             "else the local data/chrome_profiles/<profile>/",
    )
    parser.add_argument(
        "--chrome-exe",
        default=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        help="Path to chrome.exe. Default: Google Chrome on Windows. "
             "Set to '' to force the bundled Chromium.",
    )
    parser.add_argument(
        "--wait-seconds",
        type=int,
        default=120,
        help="If LinkedIn is not logged in, poll for this many seconds "
             "for the user to log in manually. 0 = no waiting.",
    )
    args = parser.parse_args()

    # Apply env overrides BEFORE importing settings
    import os
    if args.chrome_profile:
        os.environ["HYBRID_CHROME_USER_DATA_DIR"] = args.chrome_profile
    if args.chrome_exe:
        os.environ["CHROME_EXECUTABLE_PATH"] = args.chrome_exe
    if args.chrome_profile or args.chrome_exe:
        from src.core.config import get_settings
        get_settings.cache_clear()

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
            await bm.page.goto(
                "https://www.linkedin.com/feed/",
                wait_until="domcontentloaded",
                timeout=20_000,
            )
        except Exception as exc:
            log.info("smoke.nav_failed", error=str(exc))
            await bm.page.goto(
                "https://www.linkedin.com/",
                wait_until="domcontentloaded",
                timeout=20_000,
            )

        await bm.random_delay(2, 4)
        logged_in, evidence = await is_linkedin_logged_in(bm.page)

        print()
        print("=" * 60)
        if logged_in:
            print("LinkedIn LOGGED IN")
        else:
            print("LinkedIn NOT logged in (initial check)")
        print(f"   Evidence: {evidence}")
        print(f"   URL:      {bm.page.url}")
        print(f"   Title:    {await bm.page.title()!r}")
        print("=" * 60)
        print()

        if not logged_in and not args.headless and args.wait_seconds > 0:
            logged_in, evidence = await wait_for_login(bm, args.wait_seconds)
            print()
            print("=" * 60)
            if logged_in:
                print("LinkedIn now LOGGED IN")
            else:
                print("Still NOT logged in -- try again with --wait-seconds 300")
            print(f"   Final URL:   {bm.page.url}")
            print(f"   Final title: {await bm.page.title()!r}")
            print("=" * 60)

        return 0 if logged_in else 2

    finally:
        await bm.close()


if __name__ == "__main__":
    rc = asyncio.run(main())
    sys.exit(rc)
