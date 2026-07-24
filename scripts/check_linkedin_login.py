#!/usr/bin/env python3
"""Check which Chrome profile has LinkedIn logged in, and (optionally)
copy the session cookies into hybrid-applyer's persistent profile.

Run:  python scripts/check_linkedin_login.py [--import-from PROFILE]

PROFILE = "Default" | "Profile 2" | "Profile 4" | "auto"
  - "auto" (default) reads all profiles, picks the one with LinkedIn cookies
  - explicit name forces that profile

The script does NOT touch your Chrome profile — it only COPIES from it
into data/chrome_profiles/default/, then closes the source DB immediately.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

CHROME_BASE = Path(os.environ["LOCALAPPDATA"]) / "Google" / "Chrome" / "User Data"
HYBRID_PROFILE = Path("./data/chrome_profiles/default")

CANDIDATES = ["Default", "Profile 2", "Profile 4"]


def cookies_db_path(profile: str) -> Path:
    """Chrome 120+ stores cookies in Network/Cookies."""
    return CHROME_BASE / profile / "Network" / "Cookies"


def safe_read_cookies(profile: str) -> list[tuple[str, int, str]]:
    """Read LinkedIn cookies from a Chrome profile. Returns [(name, len, host), ...].

    Uses a temp copy to avoid lock conflicts with running Chrome.
    """
    src = cookies_db_path(profile)
    if not src.exists():
        return []
    tmp = Path(tempfile.gettempdir()) / f"_chrome_{profile}_{os.getpid()}.db"
    try:
        # best-effort copy; if locked, will return []
        shutil.copy2(src, tmp)
    except (PermissionError, OSError):
        # Try opening the source directly in read-only shared mode (Windows)
        try:
            db = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
            cur = db.cursor()
            cur.execute(
                "SELECT name, length(encrypted_value), host_key FROM cookies "
                "WHERE host_key LIKE '%linkedin%'"
            )
            return cur.fetchall()
        except Exception:
            return []
    try:
        db = sqlite3.connect(tmp)
        cur = db.cursor()
        cur.execute(
            "SELECT name, length(encrypted_value), host_key FROM cookies "
            "WHERE host_key LIKE '%linkedin%'"
        )
        return cur.fetchall()
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass


def find_linkedin_profile() -> tuple[str, list[tuple[str, int, str]]] | None:
    """Return (profile_name, cookies) of the profile that has LinkedIn cookies."""
    for p in CANDIDATES:
        cookies = safe_read_cookies(p)
        if any(name == "li_at" for name, _, _ in cookies):
            return p, cookies
    return None


def import_chrome_session(profile: str) -> int:
    """Copy Cookies + Login Data from a Chrome profile into hybrid-applyer's
    persistent profile. Returns the number of files copied.
    """
    src_dir = CHROME_BASE / profile
    HYBRID_PROFILE.mkdir(parents=True, exist_ok=True)

    # Files to copy (Chrome session essentials for LinkedIn)
    files_to_copy = [
        "Cookies",         # legacy location (Chrome < 120)
        "Network/Cookies", # Chrome 120+ location
        "Login Data",
        "Preferences",
        "Secure Preferences",
    ]
    copied = 0
    for fname in files_to_copy:
        src = src_dir / fname
        if not src.exists():
            continue
        dst = HYBRID_PROFILE / fname
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(src, dst)
            copied += 1
            print(f"  ✅ copied {src.relative_to(CHROME_BASE)} -> {dst.relative_to(Path.cwd())}")
        except (PermissionError, OSError) as exc:
            print(f"  ⚠️  could not copy {fname}: {exc}")
    return copied


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--import-from",
        default="auto",
        help="Chrome profile to import from: Default, 'Profile 2', 'Profile 4', or 'auto'",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Just check, don't import",
    )
    args = parser.parse_args()

    print(f"Chrome user data: {CHROME_BASE}")
    print(f"Hybrid profile:   {HYBRID_PROFILE.absolute()}")
    print()

    print("=== LinkedIn cookie scan ===")
    for p in CANDIDATES:
        cookies = safe_read_cookies(p)
        if cookies:
            print(f"  {p}: {len(cookies)} LinkedIn cookies")
            for name, length, host in cookies[:6]:
                marker = " ← li_at (auth token)" if name == "li_at" else ""
                print(f"    - {host:35s} {name:25s} ({length}B){marker}")
        else:
            print(f"  {p}: no LinkedIn cookies (or Chrome locked the file)")

    if args.check_only:
        return 0

    if args.import_from == "auto":
        result = find_linkedin_profile()
        if not result:
            print()
            print("❌ No Chrome profile with LinkedIn cookies was found.")
            print("   Close Chrome, then run again, OR pass --import-from <profile>.")
            return 1
        profile, cookies = result
        print(f"\n>>> Auto-detected LinkedIn profile: {profile}")
    else:
        profile = args.import_from
        cookies = safe_read_cookies(profile)
        if not cookies:
            print(f"\n❌ Profile {profile!r} has no LinkedIn cookies (or file is locked).")
            return 1
        print(f"\n>>> Using profile: {profile}")

    print(f"\n=== Importing session from '{profile}' to hybrid-applyer ===")
    n = import_chrome_session(profile)
    print(f"\n✅ Imported {n} files.")
    print(f"   Next: run `python -m src.cli run --mode headful --max-jobs 1`")
    print(f"   to verify LinkedIn is recognized as logged-in.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
