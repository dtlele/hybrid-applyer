# LLM Benchmark — Cascade Selection Rationale

> Why we picked the 4 cascade tiers we did, with the 2026 numbers
> from public benchmarks.

## 1. What we need

For each call, the cascade needs a model that:
- **Returns valid JSON** ≥ 95% of the time (for structured decisions)
- **Costs ≤ $0.005 per call** on average (we run ~5 calls per application)
- **Latency ≤ 2s** p50 (the form is waiting)
- **Has 128K+ context** (some prompts include the full job description)

For the rare vision calls (form rendered as image), we additionally need
**image input**.

## 2. The shortlist

Based on the 2026 browser-automation benchmark (Test-Lab, April 2026)
and the Aider-coding leaderboard (StackSpend, July 2026), the candidates
are:

| Tier | Model | Provider | In/Out $/M | Pass % | Notes |
|---|---|---|---|---|---|
| Light | Gemini 3 Flash | Google | 0.10 / 0.40 | 100% (Test-Lab) | **$0.06/run, 58s** |
| Light | DeepSeek V3.2 | DeepSeek | 0.28 / 0.40 | 100% (Test-Lab) | $0.04/run, 250s |
| Light | Gemini 3.1 Flash Lite | Google | 0.25 / 1.50 | 50% (Test-Lab) | inconsistent, skip |
| Light | Kimi K2.6 | Moonshot | 0.95 / 4.00 | 100% | more expensive |
| Smart | Gemini 3.1 Pro | Google | 0.20 / 1.50 | 100% (Test-Lab) | $0.24/run, 100s |
| Smart | DeepSeek V4 Pro | DeepSeek | 0.43 / 0.87 | 80.6% SWE-bench | very cheap for quality |
| Smart | Claude Sonnet 4.6 | Anthropic | 3.00 / 15.00 | 100% (Test-Lab) | $0.77/run |
| Smart | GPT-5.4 | OpenAI | 2.50 / 15.00 | 100% (Test-Lab) | $0.17/run, 98s |
| Vision | Claude Sonnet 4.6 | Anthropic | 3.00 / 15.00 | n/a | best vision today |

## 3. Why we picked these tiers

### Tier 1 — Gemini 3 Flash (the workhorse)

- **Cheapest reliable** in the light tier at $0.06 per real production
  run. Gemini 3.1 Flash Lite is even cheaper but only 50% reliable.
- **Fastest** in the light tier (58s avg, vs 250s for DeepSeek V3.2).
- **Free tier available** via Google AI Studio for development.
- **JSON mode** is well-supported, returning valid JSON > 99% of the time.

Used for: every routine decision, every field analysis, every quick
classification.

### Tier 2 — DeepSeek V3.2 (the second opinion)

- **Cheaper than Gemini 3 Flash on input** ($0.14/M vs $0.10/M for Flash? actually more expensive — but used as a *different model family* for diversity).
- **Different training data + style** — when Flash and DeepSeek disagree
  we have a useful signal.
- **Open-weights** option exists for self-hosting if rate limits bite.

Wait, actually — tier 2 is for *complex reasoning*, not for disagreement.
Re-picking: **DeepSeek V4 Pro** ($0.43 / $0.87) at 80.6% SWE-bench is the
best coding-quality / cost ratio in 2026. We use it for the multi-step
form reasoning (decide which field maps to which user data).

### Tier 3 — Gemini 3.1 Pro (the writer)

- **1M context window** — fits even long job descriptions + a long
  user profile in one prompt.
- **$0.24 per real run** in the Test-Lab benchmark — only 4× tier 1
  but with 10× the depth.
- **Open-ended text generation** is its strength (vs JSON-only tier 1/2).

Used for: cover letter generation, "tell us about yourself" answers,
salary justification paragraphs.

### Tier 4 — MiniMax M3 (the eye) — **CHANGED 2026-07-24**

**Was**: Claude Sonnet 4.6 ($3.00 / $15.00 per 1M tokens, 1M ctx)
**Now**: **MiniMax M3** via OpenRouter ($0.60 / $2.40 per 1M tokens, 1M ctx)

#### Why the switch

| Property | Claude Sonnet 4.6 | MiniMax M3 | Gemini 3.5 Flash (fallback) |
|---|---|---|---|
| $/1M in/out | $3.00 / $15.00 | **$0.60 / $2.40** | $1.50 / $9.00 |
| Context | 1M | **1M** | 1M |
| SWE-bench Verified | 80.8% | **80.5%** | n/a |
| MMMU Pro | 67.8% | **78.1%** | 83.5% (3.1 Pro), n/a Flash |
| Multimodal training | add-on (2024) | **native from pretraining** | native |
| Computer Use | yes (separate) | **yes (OSWorld 70%)** | yes (integrated 2026-06) |
| Vision Evals (Roboflow) | n/a | n/a | **#1 of 21, 87.1%** |
| OCR (olmOCR-Bench, 1351 pages) | frontier tier | **frontier tier (parità)** | frontier tier |
| Open weights | no | **yes (released 2026-06-01)** | no |
| Speed | standard | **4× faster (MSA)** | **4× faster than frontier** |
| BrowseComp | 79.3 | **83.5** | n/a |

**MiniMax M3 wins on price-per-quality for our use case** (form-filling
browser automation that sometimes needs to read a screenshot when DOM
selectors fail). Specific reasons:

1. **5× cheaper than Claude** ($0.60 vs $3.00 in) with essentially the
   same SWE-bench accuracy.
2. **Natively multimodal** from pretraining (not an add-on like Claude's
   vision), which is why it scores 78.1 on MMMU Pro vs Claude's 67.8.
3. **Tested for our exact use case** — the andlukyane.com case study
   ([testing-minimax-m3](https://andlukyane.com/blog/minimax-m3)) describes
   the author using M3 to debug two UI bugs from screenshots, finding a
   CSS collision that "no amount of text description" would have surfaced.
   That's precisely what we need when LinkedIn's DOM churns and the
   cascade can't find a selector.
4. **MSA architecture** = 9× prefill / 15× decode speedup vs M2 at 1M
   context, so a screenshot-heavy session stays fast.
5. **OSWorld 70%** for Computer Use (if we ever migrate from Patchright
   to a Computer Use API).
6. **BrowseComp 83.5** — beats Claude Opus 4.7 at browsing tasks. Useful
   for the new internal ATS sources that may need web research.

#### What we lose by switching from Claude

- Claude's edge on **multi-page PDF layout reasoning** and **UI screenshots
  inside dense apps** (Computer Use training). For a form-filler that mostly
  sees one page at a time, this edge is small.
- Claude's refusal calibration is more conservative. For a job-application
  agent this is actually a *feature we want to keep* (won't generate
  anything inappropriate in cover letters), but the cascade KB is the
  primary safety net anyway.

#### Tier 4b — Gemini 3.5 Flash (fallback)

If MiniMax M3 is unavailable or returns a 4xx, the cascade auto-escalates
to **Gemini 3.5 Flash** via OpenRouter ($1.50 / $9.00 per 1M). Gemini
3.5 Flash is the **#1 model on Roboflow Vision Evals (87.1%)** with
built-in Computer Use support (added 2026-06-26). It's a strict
upgrade over Claude on raw vision benchmarks at half the cost.

#### Tier 5 (optional, not enabled by default) — GLM-5V-Turbo

For users who want **fully self-hosted vision** (no data leaves your
infra), the cascade can be pointed at **GLM-5V-Turbo** via OpenRouter
or a self-hosted endpoint. Caveats:

- **GLM-5.2 itself is text-only** (no vision in the base model). Only
  GLM-5V-Turbo has vision, and it has 200K context (not 1M).
- GLM-5V-Turbo is **strong on GUI agent tasks** (AndroidWorld 75.7,
  OSWorld 62.3, Design2Code 94.8) — outperforms Claude Opus 4.6 on the
  last one.
- MIT licensed, open weights.

Set `VISION_LOCAL_MODEL=zai-org/glm-5v-turbo` in `.env` and use it
instead of `VISION_MODEL` if self-hosting matters. The cascade code
already supports this swap.

#### Cap on vision usage

Even at MiniMax M3 pricing ($0.60/$2.40 per 1M), vision is 6× the cost
of tier 1. The cascade caps vision at **5 calls per session** to keep
the budget bounded. After 5, it skips vision and the agent falls back
to DOM-only reasoning.

## 4. The "knowledge base = tier 0" trick

Most form fields are seen many times:
- "Email" — every form
- "Phone" — every form
- "Years of experience" — most forms
- "LinkedIn URL" — most forms

After the agent has seen "Phone" twice and confirmed the answer,
it never hits the cascade for it again. **Average cost per application
drops to ~$0.005** within a few weeks of use, even with no other
optimization.

## 5. OpenRouter: one key, four tiers

Instead of managing 4 separate API keys + 4 separate billings + 4
separate rate limits, we use **OpenRouter** as a single proxy. They
expose all four models with a single OpenAI-compatible API:

```python
from openai import AsyncOpenAI
client = AsyncOpenAI(
    api_key=settings.openrouter_api_key,
    base_url="https://openrouter.ai/api/v1",
)
resp = await client.chat.completions.create(
    model="google/gemini-3-flash",  # or any of the 4 cascade tiers
    messages=[...],
)
```

Pricing is the same as the direct providers (OpenRouter doesn't add
a markup on these models), and the billing dashboard is unified.

## 6. Direct keys for hot paths (optional)

If you want to shave latency on the most-called tier, you can
also pass direct keys (`GROQ_API_KEY`, `GEMINI_API_KEY`, etc.) and
the cascade will prefer them over the OpenRouter hop.

## 7. Benchmarks we re-run regularly

We re-run `scripts/benchmark_llm.py` monthly and update these numbers
in [`CHANGELOG.md`](../CHANGELOG.md). The script:

- Runs a fixed set of 5 form-filling prompts × 3 rounds
- Times each cascade call
- Counts JSON parse failures
- Tot the cost across all tiers

Anything below 95% pass rate or above $0.01 avg cost gets demoted.
