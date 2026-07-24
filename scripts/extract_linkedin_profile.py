#!/usr/bin/env python3
"""Connect to an already-running Chrome via CDP (localhost:9222) and
extract the user's LinkedIn profile data.

Prereqs:
  1. Chrome running with --remote-debugging-port=9222
  2. LinkedIn logged in and a tab open on linkedin.com

LinkedIn's 2024-2026 redesign removed most named CSS classes, so this
script does a hybrid extraction:
  - og:title / og:description for name + headline
  - main innerText dump for everything else
  - Regex parsing in Python to pull structured fields
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from patchright.async_api import async_playwright
from src.core.logger import configure_logging, get_logger

log = get_logger("linkedin_extract")

CDP_URL = "http://localhost:9222"
SECTION_HEADERS = {
    "About", "Experience", "Education", "Licenses & certifications",
    "Skills", "Top skills", "Top Skills",  # LinkedIn 2025+ uses "Top skills"
    "Recommendations", "Honors & awards", "Languages", "Projects",
    "Volunteer experience", "Publications", "Interests", "Contact info",
    "Featured", "Achievements", "Activity", "Posts", "Reactions",
    "Analytics", "Private to you", "Discover who's viewed your profile",
}
EMP_TYPES = {"Full-time", "Part-time", "Self-employed", "Freelance", "Contract", "Internship", "Apprenticeship", "Temporary"}


def parse_profile(body_text: str, og_title: str) -> dict:
    """Parse a LinkedIn profile from its body text. Returns a dict."""
    lines = [l.strip() for l in body_text.split("\n") if l.strip()]

    # LinkedIn 2024+ nav items that look like names but aren't.
    NAV_NOISE = {
        "Home", "My Network", "Jobs", "Messaging", "Notifications", "Me", "For Business",
        "Resources", "Enhance profile", "Add section", "Open to", "Activity",
        "Articles", "Videos", "People", "Companies", "Schools", "Groups", "Courses",
        "Services", "Products", "Connect", "Follow", "View", "Show all", "See all",
        "Try Premium", "Sign in", "Join now", "Skip to", "Home Feed", "My items",
        "Recent", "Saved", "Groups you might", "People you may know", "Explore",
    }

    # Name: from og:title ("Mauro Lo Presti | LinkedIn") or first 2-4 word capitalized line
    # that isn't a nav item.
    name = ""
    if og_title:
        name = og_title.split("|")[0].split(" - ")[0].strip()
    if not name or name in NAV_NOISE:
        for line in lines:
            words = line.split()
            if (2 <= len(words) <= 4
                    and len(line) < 50
                    and all(w[0].isupper() for w in words if w[0].isalpha())
                    and not any(c.isdigit() for c in line)
                    and line not in NAV_NOISE
                    and "Skip" not in line):
                name = line
                break

    # Headline: line after first occurrence of name (LinkedIn prints hero 2x)
    headline = ""
    for i, line in enumerate(lines):
        if line == name and i + 1 < len(lines):
            nxt = lines[i + 1]
            if nxt == name and i + 2 < len(lines):
                headline = lines[i + 2]
            elif nxt in NAV_NOISE and i + 2 < len(lines):
                # LinkedIn sometimes inserts nav items between hero block lines
                headline = lines[i + 2]
            else:
                headline = nxt
            break

    # Location: line before "Contact info", skipping the "·" separator
    location = ""
    for i, line in enumerate(lines):
        if "Contact info" in line and i > 0:
            # Walk back over "·" and similar separators
            j = i - 1
            while j > 0 and lines[j] in ("·", "‎", "", "•", "|"):
                j -= 1
            if j > 0 and lines[j] not in NAV_NOISE:
                location = lines[j]
            break

    # About: between "About" header and the next section header
    about = ""
    if "About" in lines:
        i = lines.index("About")
        for j in range(i + 1, min(i + 30, len(lines))):
            if lines[j] in SECTION_HEADERS:
                break
            about += " " + lines[j]
        about = about.strip()

    # About: between "About" header and the next section header
    about = ""
    if "About" in lines:
        i = lines.index("About")
        for j in range(i + 1, min(i + 30, len(lines))):
            if lines[j] in SECTION_HEADERS:
                break
            about += " " + lines[j]
        about = about.strip()

    # Experience: parse between "Experience" header and next section.
    # Each experience: title | company | emp_type | date_range
    experiences: list[str] = []
    if "Experience" in lines:
        i = lines.index("Experience")
        exp_lines: list[str] = []
        for j in range(i + 1, min(i + 100, len(lines))):
            if lines[j] in SECTION_HEADERS:
                break
            exp_lines.append(lines[j])
        # Group: an experience ends when we hit a date range
        current: list[str] = []
        for line in exp_lines:
            is_date = (
                bool(re.search(r"\b(19|20)\d{2}\b", line))
                and ("-" in line or "–" in line or "to" in line.lower()
                     or "present" in line.lower() or "oggi" in line.lower()
                     or "attualmente" in line.lower())
            )
            if is_date:
                current.append(line)
                experiences.append(" | ".join(current))
                current = []
            else:
                current.append(line)
        if current:
            experiences.append(" | ".join(current))
        experiences = [e for e in experiences if len(e) > 5][:8]

    # Education: similar pattern (school | degree | dates)
    educations: list[str] = []
    if "Education" in lines:
        i = lines.index("Education")
        edu_lines: list[str] = []
        for j in range(i + 1, min(i + 50, len(lines))):
            if lines[j] in SECTION_HEADERS:
                break
            edu_lines.append(lines[j])
        current = []
        for line in edu_lines:
            is_date = bool(re.search(r"\b(19|20)\d{2}\b", line)) and (
                "-" in line or "–" in line or "to" in line.lower()
                or "present" in line.lower()
            )
            if is_date:
                current.append(line)
                educations.append(" | ".join(current))
                current = []
            else:
                current.append(line)
        if current:
            educations.append(" | ".join(current))
        educations = [e for e in educations if len(e) > 5][:5]

    # Skills: between "Skills" OR "Top skills" header and next section.
    # LinkedIn 2025 shows skills in a horizontal scrollable row.
    skills: list[str] = []
    skills_start = -1
    for header in ("Skills", "Top skills", "Top Skills"):
        if header in lines:
            skills_start = lines.index(header)
            break
    if skills_start >= 0:
        i = skills_start
        for j in range(i + 1, min(i + 80, len(lines))):
            if lines[j] in SECTION_HEADERS:
                break
            line = lines[j]
            if (re.match(r"^\d+\s+endorsement", line, re.IGNORECASE)
                    or "Endorsed by" in line or "endorsements" in line.lower()):
                continue
            if (2 <= len(line) <= 40
                    and not re.search(r"\b(19|20)\d{2}\b", line)
                    and "@" not in line
                    and "Endorse" not in line
                    and not line.startswith("Show")
                    and not line.startswith("+")
                    and line not in NAV_NOISE):
                skills.append(line)
        skills = list(dict.fromkeys(skills))[:20]

    return {
        "name": name,
        "headline": headline,
        "location": location,
        "about": about,
        "experiences": experiences,
        "educations": educations,
        "skills": skills,
    }


async def main() -> int:
    configure_logging(level="INFO", quiet=False)
    p = await async_playwright().start()
    try:
        browser = await p.chromium.connect_over_cdp(CDP_URL)
        log.info("cdp.connected", contexts=len(browser.contexts))

        # Find the LinkedIn tab
        target_page = None
        for ctx in browser.contexts:
            for page in ctx.pages:
                if "linkedin.com" in page.url:
                    target_page = page
                    break
            if target_page:
                break

        if not target_page:
            log.error("no_linkedin_tab")
            return 1

        log.info("found_tab", url=target_page.url)

        # If we're not on a profile page yet, navigate. Otherwise reuse.
        if "/in/" not in target_page.url:
            # Try to find the logged-in user's vanity URL from the nav bar
            log.info("navigating_to_feed_first")
            await target_page.goto(
                "https://www.linkedin.com/feed/", wait_until="domcontentloaded", timeout=15_000
            )
            await asyncio.sleep(2)
            hrefs = await target_page.evaluate(
                "() => Array.from(document.querySelectorAll('a[href*=\"/in/\"]'))"
                ".map(a => a.getAttribute('href') || '')"
            )
            for h in hrefs:
                if "/me/" in h:
                    continue
                m = re.search(r"/in/([a-zA-Z0-9\-_]+)", h)
                if m and m.group(1) not in ("me", "sales", "jobs", "learning", "company", "groups"):
                    target_vanity = m.group(1)
                    break
            else:
                log.error("no_vanity_url")
                return 1
            profile_url = f"https://www.linkedin.com/in/{target_vanity}/"
        else:
            m = re.search(r"/in/([a-zA-Z0-9\-_]+)", target_page.url)
            target_vanity = m.group(1) if m else "me"
            profile_url = target_page.url

        log.info("navigating", url=profile_url)
        await target_page.goto(profile_url, wait_until="domcontentloaded", timeout=20_000)
        await asyncio.sleep(2)

        # Scroll the page to load lazy content (Experience, Education, Skills)
        # LinkedIn loads these in chunks as you scroll. We do 5 scrolls with
        # 1.5s pause each to give time for network requests.
        for scroll_step in range(6):
            await target_page.evaluate(
                "() => window.scrollBy(0, window.innerHeight)"
            )
            await asyncio.sleep(1.5)
        # Scroll back to top
        await target_page.evaluate("() => window.scrollTo(0, 0)")
        await asyncio.sleep(2)

        # Extract
        raw = await target_page.evaluate(
            """() => {
                const m = (sel) => {
                    const el = document.querySelector(sel);
                    return el ? (el.getAttribute('content') || el.innerText || '').trim() : '';
                };
                return {
                    og_title: m('meta[property="og:title"]'),
                    og_description: m('meta[property="og:description"]'),
                    body_text: document.body.innerText || '',
                };
            }"""
        )

        # Save raw data
        Path("./data/linkedin_profile.txt").write_text(
            raw["body_text"], encoding="utf-8"
        )
        Path("./data/linkedin_profile.html").write_text(
            await target_page.content(), encoding="utf-8"
        )

        parsed = parse_profile(raw["body_text"], raw["og_title"])
        parsed["slug"] = target_vanity
        parsed["profile_url"] = profile_url
        parsed["og_description"] = raw["og_description"]

        out = Path("./data/linkedin_profile.json")
        out.write_text(json.dumps(parsed, indent=2, ensure_ascii=False), encoding="utf-8")

        print()
        print("=" * 60)
        print(f"Name:      {parsed.get('name', '?')}")
        print(f"Headline:  {parsed.get('headline', '?')[:120]}")
        print(f"Location:  {parsed.get('location', '?')}")
        print(f"Experiences: {len(parsed.get('experiences', []))}")
        for e in parsed.get("experiences", [])[:3]:
            print(f"   - {e[:120]}")
        print(f"Educations: {len(parsed.get('educations', []))}")
        for e in parsed.get("educations", [])[:2]:
            print(f"   - {e[:120]}")
        print(f"Skills ({len(parsed.get('skills', []))}): {', '.join(parsed.get('skills', [])[:10])}")
        print(f"About:     {parsed.get('about', '')[:200]}")
        print(f"Saved to:  {out.absolute()}")
        print("=" * 60)
        return 0
    finally:
        try:
            await p.stop()
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
