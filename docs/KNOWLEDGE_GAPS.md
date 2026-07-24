# Knowledge Gaps — What V2 Doesn't Do (Yet)

> A live list of known limitations and where the next work goes.
> When you start working on one, move it to the "in progress" column
> and link the PR.

## Status legend

- 🔴 **Missing** — not implemented, would be a useful contribution
- 🟡 **Stub** — interface exists, needs concrete implementation
- 🟢 **Done** — in main, ready to use
- ⚪ **Out of scope** — deliberately not building

## Sources

| Source | Status | Notes |
|---|---|---|
| LinkedIn Easy Apply | 🟢 | Main source. Full support. |
| LinkedIn external apply | 🟡 | Reads external URL, doesn't follow yet |
| Indeed | 🟡 | Stub in `src/jobs/sources/indeed.py` |
| InfoJobs | 🔴 | Not started |
| Greenhouse ATS | 🟢 | Generic selectors in `internal.py` |
| Lever ATS | 🟡 | Needs specific selectors |
| Workday | 🔴 | Complex, needs dedicated work |
| SmartRecruiters | 🔴 | Not started |
| Custom internal portal | 🟢 | JSON-config driven, very flexible |

## Profile

| Feature | Status | Notes |
|---|---|---|
| Single user profile | 🟢 | `src/profile/user_data.py` |
| Multi-profile | 🟢 | `src/profile/multi_profile.py` |
| CV PDF parser | 🟡 | Basic text extraction only |
| Cover letter auto-generation | 🟢 | Tier 3 cascade |
| LinkedIn profile import | 🔴 | Was in v1, dropped for V2 |
| Multi-language profile (EN/IT) | 🔴 | Not started |

## Form filling

| Feature | Status | Notes |
|---|---|---|
| Standard inputs (text/select/checkbox) | 🟢 | Tier 1 cascade |
| Date pickers | 🟡 | Heuristic only |
| File upload (CV) | 🟡 | Fixed path, no dynamic |
| Rich text editor | 🔴 | Not supported |
| Multi-step form navigation | 🟢 | SmartFiller |
| "Tell us about yourself" essays | 🟢 | Tier 3 cascade |
| Salary expectation negotiation | 🟢 | Profile field |
| Work authorization (visa) | 🟢 | Profile field |

## Anti-detection

| Feature | Status | Notes |
|---|---|---|
| Patchright (stealth Playwright) | 🟢 | Main approach |
| Persistent Chrome profile | 🟢 | Per-session |
| Jittered delays | 🟢 | `random_delay` |
| Human-like mouse | 🟢 | Bezier curves |
| Human-like typing | 🟢 | Poisson-distributed speed |
| TLS fingerprint rotation | 🔴 | Not fixable from JS — needs managed infra |
| Proxy rotation | ⚪ | Out of scope for personal use |
| Daily quota | 🟢 | Default 40/day |
| 30-min cooldown on detection | 🟡 | Tracked in quota, no auto-engage yet |

## LLM

| Feature | Status | Notes |
|---|---|---|
| 4-tier cascade | 🟢 | KB → Flash → DeepSeek → Pro → **MiniMax M2.5** (vision) |
| Knowledge base | 🟢 | SQLite + fuzzy match |
| Cost tracking per call | 🟢 | In CascadeStats |
| OpenRouter as single key | 🟢 | Recommended |
| Direct provider keys (Groq/Gemini) | 🟡 | Optional, falls back to OpenRouter |
| Vision tier 4: **MiniMax M2.5** | 🟢 | $0.30/$1.20, 197K ctx, native multimodal text+image+audio+video+music |
| Vision tier 4b: Gemini 3.5 Flash | 🟢 | $1.50/$9.00, #1 Roboflow Vision Evals |
| Vision tier 5: GLM-5V-Turbo | 🟡 | Open-weights self-hosted, 200K ctx only |
| LLM benchmark script | 🟢 | `scripts/benchmark_llm.py` |
| Embedding-based KB | 🔴 | Future work (semantic search) |
| Multi-model ensemble | 🔴 | Future work (vote between 2 models) |
| Vision call cap per session | 🟢 | Max 5 vision calls to bound cost |
| `_try_anthropic_vision_legacy` | 🟢 | Kept for users who want to bypass OpenRouter |

## Output & analytics

| Feature | Status | Notes |
|---|---|---|
| SQLite tracker | 🟢 | `src/output/tracker.py` |
| Excel export | 🟢 | `src/output/excel.py` |
| Daily stats | 🟢 | `/stats` command |
| Application history view | 🟡 | CLI only, no UI |
| Web dashboard | 🔴 | Future work |
| Email digest (weekly) | 🔴 | Future work |

## Scheduler

| Feature | Status | Notes |
|---|---|---|
| Cron-style scheduling | 🟢 | `src/scheduler/cron.py` |
| Multiple schedules (different keywords) | 🔴 | Future work |
| Skip-on-detection cooldown | 🟡 | Manual today |
| Smart scheduling (best time of day) | 🔴 | Future work |

## Infrastructure

| Feature | Status | Notes |
|---|---|---|
| CLI (typer) | 🟢 | `src/cli.py` |
| Local run | 🟢 | `python -m src.cli run` |
| Docker | 🔴 | `Dockerfile` exists, needs work |
| Docker Compose | 🔴 | With profile + KB volumes |
| GitHub Actions CI | 🟢 | `.github/workflows/ci.yml` |
| Auto-branch workflow | 🟢 | `.github/workflows/auto-branch.yml` |
| Conventional Commits | 🟢 | `commitlint` + pre-commit |
| Pre-commit hooks | 🟢 | `.pre-commit-config.yaml` |
| PyPI publish on tag | 🟢 | `.github/workflows/release.yml` |
| Telegram notification on PR | 🟢 | `.github/workflows/pr-checks.yml` |

## Known sharp edges

These will bite you if you're not aware:

1. **LinkedIn changes their DOM weekly.** Selectors in
   `src/jobs/sources/linkedin.py` will go stale. The auto-recovery
   logic in the reasoning agent catches most cases, but expect to
   need to fix selectors 1-2× per month.
2. **Daily quota reset is at local midnight, not 24h from start.**
   If you start a session at 23:30, you have 30 minutes before the
   counter resets.
3. **Patchright fork may lag Playwright.** If a Playwright update
   breaks Patchright, you're stuck until the fork catches up.
4. **aiogram 3 polling can miss rapid taps.** The dispatcher is
   single-threaded; if a user spams 5 buttons in 1 second, only the
   last one is processed. Use webhook mode in production.
5. **The KB never expires old patterns.** If LinkedIn changes
   a dropdown from "0-2 / 3-5 / 6+" to "0-3 / 4-7 / 8+", the old
   answer will be returned. Add a `last_verified_ts` column and
   expire patterns older than 30 days (TODO).

## Out of scope (deliberately)

- **Multi-account rotation** — too risky, against LinkedIn ToS
- **Auto-followup** — needs email integration, complex
- **Cover letter personalization per company** — out of scope; the
  current answer is generic but tailored to the job description
- **Salary negotiation** — pure chaos, off-topic
- **Interview prep / scheduling** — needs calendar integration

## How to contribute

Pick a 🟡 or 🔴 item, open an issue to discuss, then a PR. The
architecture in [`ARCHITECTURE.md`](ARCHITECTURE.md) is the
contract — new sources follow the `JobSource` ABC, new form
types extend `SmartFormFiller`, etc.
