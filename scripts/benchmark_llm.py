#!/usr/bin/env python3
"""Benchmark LLM providers on a fixed set of form-filling prompts.

Run: `python scripts/benchmark_llm.py --rounds 3`
Outputs: cost, latency, success rate per tier.

Updated 2026-07-24: added vision benchmark using a tiny PNG (a 1x1
white pixel) so we can compare MiniMax M3 vs Gemini 3.5 Flash on a
real image-input call. The vision call costs the model an image
token premium, so it's typically 100-300 tokens.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path

from src.llm.cascade import LLMCascade, Tier
from src.knowledge.base import KnowledgeBase

PROMPTS = [
    # (label, prompt, expected_keys)
    (
        "name",
        'Extract the full name from this job posting. Return JSON: {"first_name": "...", "last_name": "..."}',
        ["first_name", "last_name"],
    ),
    (
        "email",
        'Suggest a professional email for a "Senior QA Automation Engineer". Return JSON: {"email": "..."}',
        ["email"],
    ),
    (
        "years_experience",
        'The user has 6 years of QA + 2 years of dev experience. Return JSON: {"years": <int>}',
        ["years"],
    ),
    (
        "salary",
        'Expected RAL for a senior QA in Italy, remote. Return JSON: {"ral_eur": <int>, "range": "..."}',
        ["ral_eur"],
    ),
    (
        "cover_letter",
        'Write a 3-sentence cover letter for "Senior QA Automation Engineer" at "Acme Corp".',
        [],
    ),
]

# Tiny 1x1 white PNG (89 bytes) for the vision benchmark. The model still
# gets billed for image tokens, so this is the cheapest possible vision call.
TINY_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9ZptE2oAAAAASUVORK5CYII="
)

VISION_PROMPT = (
    "Describe what is in this image in one sentence. "
    "If the image is blank or near-blank, say so explicitly."
)


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument(
        "--include-vision",
        action="store_true",
        help="Also run a vision benchmark (costs ~$0.005 per round)",
    )
    args = parser.parse_args()

    cascade = LLMCascade(kb=KnowledgeBase())

    results: dict[str, list[dict]] = {tier.value: [] for tier in Tier}
    for round_idx in range(args.rounds):
        print(f"\n========== Round {round_idx + 1} / {args.rounds} ==========")
        for label, prompt, expected in PROMPTS:
            r = await cascade.query(prompt, json_mode=bool(expected), max_tier=Tier.VISION)
            ok = True
            if expected:
                try:
                    data = json.loads(r.text)
                    ok = all(k in data for k in expected)
                except Exception:
                    ok = False
            results[r.tier.value].append(
                {
                    "label": label,
                    "ok": ok,
                    "latency_ms": r.latency_ms,
                    "cost_usd": r.cost_usd,
                }
            )
            status = "✅" if ok else "❌"
            print(
                f"  {status} {label:25s} tier={r.tier.value:8s} "
                f"{r.latency_ms:5d}ms ${r.cost_usd:.5f}"
            )

        if args.include_vision:
            print("  --- vision (image input) ---")
            r = await cascade.query(
                VISION_PROMPT,
                json_mode=False,
                image_b64=TINY_PNG_B64,
                max_tier=Tier.VISION,
            )
            results[r.tier.value].append(
                {
                    "label": "vision_tiny",
                    "ok": bool(r.text and len(r.text) > 5),
                    "latency_ms": r.latency_ms,
                    "cost_usd": r.cost_usd,
                }
            )
            print(
                f"  {'✅' if r.text else '❌'} {'vision_tiny':25s} tier={r.tier.value:8s} "
                f"{r.latency_ms:5d}ms ${r.cost_usd:.5f}"
            )

    # Summary
    print("\n" + "=" * 60)
    print("BENCHMARK SUMMARY")
    print("=" * 60)
    for tier, rows in results.items():
        if not rows:
            continue
        n = len(rows)
        ok = sum(1 for r in rows if r["ok"])
        avg_ms = sum(r["latency_ms"] for r in rows) / n
        avg_cost = sum(r["cost_usd"] for r in rows) / n
        print(
            f"  {tier:10s}: {n:3d} calls, {ok:3d} ok ({100 * ok / n:5.1f}%), "
            f"avg {avg_ms:6.0f}ms, avg ${avg_cost:.5f}"
        )
    total_cost = sum(r["cost_usd"] for tier in results.values() for r in tier)
    print(f"\n  Total cost: ${total_cost:.5f}")
    print(f"  Cascade stats: {json.dumps(cascade.stats.as_dict(), indent=2)}")


if __name__ == "__main__":
    asyncio.run(main())
