"""Anti-detection helpers: human-like mouse movement, scroll, typing."""

from __future__ import annotations

import asyncio
import math
import random
from typing import Tuple

from patchright.async_api import Page


async def human_mouse_move(page: Page, target_xy: Tuple[int, int], *, steps: int = 20) -> None:
    """Bezier-curve mouse move from current position to target with random jitter."""
    # Patchright API doesn't expose mouse.move; we use page.mouse.move which is linear by default.
    # We approximate a curve with several intermediate waypoints.
    start_x, start_y = 0, 0
    try:
        # Try to read current position via JS (some browsers support it; if not, start at 0)
        pos = await page.evaluate("() => ({x: window.__mx || 0, y: window.__my || 0})")
        start_x, start_y = pos["x"], pos["y"]
    except Exception:
        pass

    for i in range(1, steps + 1):
        t = i / steps
        # Quadratic Bezier with one control point offset
        cx = (start_x + target_xy[0]) / 2 + random.uniform(-50, 50)
        cy = (start_y + target_xy[1]) / 2 + random.uniform(-50, 50)
        x = (1 - t) ** 2 * start_x + 2 * (1 - t) * t * cx + t ** 2 * target_xy[0]
        y = (1 - t) ** 2 * start_y + 2 * (1 - t) * t * cy + t ** 2 * target_xy[1]
        await page.mouse.move(x + random.uniform(-2, 2), y + random.uniform(-2, 2))
        await asyncio.sleep(random.uniform(0.005, 0.02))

    # Remember new position
    try:
        await page.evaluate(
            f"() => {{ window.__mx = {target_xy[0]}; window.__my = {target_xy[1]}; }}"
        )
    except Exception:
        pass


async def human_type(page: Page, selector: str, text: str, *, wpm: int = 220) -> None:
    """Type one character at a time with Poisson-distributed delays."""
    if not text:
        return
    # Focus the field first
    try:
        await page.click(selector)
    except Exception:
        pass
    avg_ms_per_char = 60_000 / (wpm * 5)  # 5 chars per word
    for ch in text:
        # Add a small jitter
        await asyncio.sleep(random.uniform(0.3, 1.5) * avg_ms_per_char / 1000)
        await page.keyboard.type(ch)


async def human_scroll(page: Page, delta_y: int) -> None:
    """Scroll with momentum (multiple small steps + decay)."""
    steps = max(5, abs(delta_y) // 50)
    per_step = delta_y / steps
    for i in range(steps):
        await page.mouse.wheel(0, per_step + random.uniform(-3, 3))
        await asyncio.sleep(random.uniform(0.01, 0.04))
