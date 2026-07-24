# Hybrid Applyer

> Self-managing, hybrid AI agent for job applications — Telegram-controlled browser automation with LLM cascade, persistent knowledge, and full audit history.

[![CI](https://github.com/dtlele/hybrid-applyer/actions/workflows/ci.yml/badge.svg)](https://github.com/dtlele/hybrid-applyer/actions/workflows/ci.yml)
[![Auto-Branch](https://github.com/dtlele/hybrid-applyer/actions/workflows/auto-branch.yml/badge.svg)](https://github.com/dtlele/hybrid-applyer/actions/workflows/auto-branch.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)

## ✨ What it does

Hybrid Applyer is a **production-grade** job-application agent that:

- 🤖 **Self-manages** — autonomous multi-step reasoning with recovery from errors, modal loops, and detection triggers
- 📱 **Hybrid control** — Telegram bot is the remote control: approve, reject, edit, and steer applications from your phone
- 🧠 **LLM cascade** — 4-tier routing across `Gemini 3 Flash → DeepSeek V3.2 → Gemini 3.1 Pro → Claude Sonnet 4.6` with knowledge-base short-circuit (zero cost for known patterns)
- 🌐 **Browser automation** — Playwright + Patchright (stealth-patched fork) with persistent Chrome profile, anti-detection jitters, daily quota
- 📋 **Internal + external portals** — Easy Apply *and* company career portals, ATS systems (Greenhouse, Lever, Workday, SmartRecruiters)
- 🗄️ **Knowledge base** — every form field, every answer, every selector is remembered and reused
- 📊 **Application tracker** — Excel + SQLite with status, score, link, history
- ⏰ **Scheduler** — cron-style autonomous runs (e.g. "search 20 jobs every morning at 9 AM")
- 🔄 **Auto-branch CI/CD** — every commit on a `feature/*` or `auto/*` branch triggers a PR; main is protected

## 🏗️ Architecture

```
┌───────────────────────────────────────────────────────────────┐
│                     HYBRID APPLYER V2                         │
├───────────────────────────────────────────────────────────────┤
│  📱 Telegram Bot (aiogram 3)                                  │
│  ├─ /start, /run, /pause, /stats, /profile, /config          │
│  ├─ Inline buttons: ✅ Approve | ❌ Reject | ✏️ Edit          │
│  └─ Push notifications: job found, applied, error, question   │
└────────────────────────┬──────────────────────────────────────┘
                         │ commands
                         ▼
┌───────────────────────────────────────────────────────────────┐
│                  ORCHESTRATOR (src/orchestrator.py)           │
│  ├─ session loop: search → decide → fill → apply → track     │
│  ├─ recovery engine (loop detection, modal close, retry)      │
│  └─ scheduler tick + manual override                          │
└────┬────────┬─────────┬──────────┬─────────────┬──────────────┘
     ▼        ▼         ▼          ▼             ▼
   Browser  LLM     Reasoning  Jobs Source   Form Filler
   (PW+PR) Cascade  Engine     (LinkedIn,    (smart + KB
                          Indeed,         + selector cache)
                          Greenhouse,
                          internal ATS)
     │        │         │          │             │
     ▼        ▼         ▼          ▼             ▼
┌──────────────────────────────────────────────────────────────┐
│  Knowledge Base (SQLite + JSON)  │  Output (Excel + SQLite)   │
│  - field_patterns                │  - applications log       │
│  - common_questions              │  - stats + analytics      │
│  - selectors_cache               │  - audit trail            │
│  - reasoning_traces              │                           │
└──────────────────────────────────────────────────────────────┘
```

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the deep dive.

## 🚀 Quick Start

### 1. Clone + install

```bash
git clone https://github.com/dtlele/hybrid-applyer.git
cd hybrid-applyer
make install
# or: pip install -e ".[dev]" && playwright install chromium && patchright install chromium
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env with your keys — at minimum OPENROUTER_API_KEY and TELEGRAM_BOT_TOKEN
```

You need:
- **One** LLM key (OpenRouter recommended — gives access to all 4 cascade tiers in one billing)
- **Telegram** bot token (create via @BotFather) and chat id (via @userinfobot)

### 3. First run

```bash
# Setup your user profile
python -m src.cli profile setup

# Launch in headful mode (you see the browser)
python -m src.cli run --mode headful --max-jobs 3

# Launch headless with Telegram control
python -m src.cli run --mode hybrid --max-jobs 20
```

The hybrid mode sends every analysis and form question to your Telegram — you tap ✅ or ✏️, the bot fills it in.

## 📱 Telegram Commands

| Command | Description |
|---|---|
| `/start` | Welcome + verify auth |
| `/run [N]` | Start a session of N jobs (default from config) |
| `/pause` | Pause the current session |
| `/resume` | Resume after pause |
| `/stats` | Today's applications + pass rate + LLM cost |
| `/profile` | Show / edit your user profile |
| `/config` | Show / edit session settings (filters, max jobs, etc.) |
| `/search <query>` | Add a custom search query to the queue |
| `/source list` | Show active job sources (LinkedIn, Indeed, internal ATS) |
| `/source add <name> <url>` | Add a custom job source (e.g. internal career portal) |
| `/review` | Review pending applications that need manual touch |
| `/kb` | Show knowledge base stats (patterns learned, savings) |
| `/help` | Command reference |

## 🧠 LLM Cascade Strategy

The cascade picks the **cheapest** model that can handle each request, with a knowledge-base short-circuit (zero API cost) for patterns we've already seen.

| Tier | Model | $/1M in/out | When |
|---|---|---|---|
| 0 | Knowledge Base | $0.00 | Field/question already seen and answered ≥ 2 times |
| 1 | Gemini 3 Flash | $0.10 / $0.40 | First-pass decision + field analysis |
| 2 | DeepSeek V3.2 | $0.14 / $0.28 | Complex reasoning (multi-step forms) |
| 3 | Gemini 3.1 Pro | $0.20 / $1.50 | Open-ended "tell us about yourself" |
| 4 | **MiniMax M2.5** | $0.30 / $1.20 | **Vision — 10× cheaper than Claude, native multimodal** |
| 4b | Gemini 3.5 Flash | $1.50 / $9.00 | Vision fallback if MiniMax unavailable |

Average cost per application: **$0.005 – $0.02** (mostly tier 0/1). See [`docs/LLM_BENCHMARK.md`](docs/LLM_BENCHMARK.md) for the full benchmark reasoning.

## 🔄 Auto-branch Workflow

Every push to a `feature/*`, `fix/*`, or `auto/*` branch:
1. Runs CI (lint + type-check + unit tests)
2. Auto-creates a PR to `main` with a Conventional Commits title
3. Posts the PR link to your Telegram

Main branch is **protected**: requires 1 review + CI green. You can override via GitHub settings.

## 📚 Documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — module design + data flow
- [`docs/LLM_BENCHMARK.md`](docs/LLM_BENCHMARK.md) — model selection rationale
- [`docs/TELEGRAM_HYBRID.md`](docs/TELEGRAM_HYBRID.md) — bot FSM + command reference
- [`docs/KNOWLEDGE_GAPS.md`](docs/KNOWLEDGE_GAPS.md) — what's still being built
- [`docs/MIGRATION_FROM_V1.md`](docs/MIGRATION_FROM_V1.md) — from `Linkedin-Applier` / `Linkedin Applyer`

## 🛡️ Security

⚠️ **Never commit `.env`**. The `.gitignore` enforces this. Rotate any keys that were committed to the legacy projects (Telegram, OpenRouter, Groq, Gemini) — they're public.

## 📜 License

MIT — see [`LICENSE`](LICENSE).
