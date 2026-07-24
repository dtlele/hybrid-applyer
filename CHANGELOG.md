# Changelog

All notable changes to **Hybrid Applyer** are documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project adheres to [Semantic Versioning](https://semver.org/).

## [2.0.1] — 2026-07-24

### Changed — vision tier 4

- **Replaced Claude Sonnet 4.6 with MiniMax M3** for the vision tier
  (5× cheaper, native multimodal from pretraining, 1M context,
  OSWorld 70%). The fallback chain now is: MiniMax M3 → Gemini 3.5
  Flash. Direct-Anthropic vision is kept as `_try_anthropic_vision_legacy`
  for users who want to bypass OpenRouter's vision markup.

### Added

- `VISION_FALLBACK_MODEL` and `VISION_LOCAL_MODEL` settings in
  `.env.example` and `config/default.yaml` for the new fallback +
  optional self-hosted tiers.
- Vision benchmark in `scripts/benchmark_llm.py` (`--include-vision`)
  using a tiny 1×1 PNG to measure the cheapest possible vision call.
- Detailed comparison table in `docs/LLM_BENCHMARK.md` covering
  Claude Sonnet 4.6 vs MiniMax M3 vs Gemini 3.5 Flash vs GLM-5V-Turbo.

## [2.0.0] — 2026-XX-XX

### 🚀 Initial public release

The first version of Hybrid Applyer, rewritten from scratch based on lessons
learned from the experimental `Linkedin-Applier` and `Linkedin Applyer`
prototypes.

#### Added

- **Self-managing orchestrator** — autonomous multi-step session loop with
  recovery from errors, modal loops, and detection triggers.
- **Hybrid Telegram control** — the bot is a real remote control: approve,
  reject, edit, pause, profile-edit, and steer applications from your phone.
- **4-tier LLM cascade** with knowledge-base short-circuit:
  Gemini 3 Flash → DeepSeek V3.2 → Gemini 3.1 Pro → Claude Sonnet 4.6.
- **Patchright** (stealth-patched Playwright fork) for browser automation
  with anti-detection jitters and daily quota.
- **SQLite knowledge base** with fuzzy pattern matching — every form field,
  every answer, every selector is remembered and reused.
- **Multi-source** — LinkedIn, internal ATS (Greenhouse/Lever/Workday),
  Indeed (stub), InfoJobs (stub).
- **Multi-profile** — different profiles for different job types.
- **Application tracker** — Excel + SQLite with status, score, link, history.
- **Cron scheduler** — `0 9 * * 1-5` style auto-runs.
- **Auto-branch CI/CD** — every `auto/*` push opens a PR for review.
- **Conventional Commits** enforced via pre-commit + commitlint.
- **OpenRouter single key** — one key, one billing, four cascade tiers.

#### Notes for migrators

This is a complete rewrite. The two experimental prototypes
(`Linkedin-Applier` and `Linkedin Applyer`) are deprecated — see
[`docs/MIGRATION_FROM_V1.md`](docs/MIGRATION_FROM_V1.md) for the path forward.

#### Security

- All previous API keys (Telegram, OpenRouter, Groq, Gemini) leaked in the
  legacy repos are public. **Rotate them before running this V2.**
