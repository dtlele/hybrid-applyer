# Architecture — Hybrid Applyer V2

> A deep dive into how the pieces fit together. If you only read one
> doc, read this one.

## 1. Goals

The system has four explicit goals, in order of priority:

1. **Self-manage.** The agent must recover from errors, modals, and
   detection triggers without human intervention.
2. **Stay cheap.** Average cost per application must stay below
   $0.02 — knowledge-base hits are free, and 80%+ of queries should
   resolve at tier 1.
3. **Be inspectable.** Every decision is logged with a reasoning
   trace, an LLM cost, and a confidence score.
4. **Stay safe.** The daily quota caps exposure to LinkedIn
   anti-automation. The Telegram bot provides a human-in-the-loop
   safety net for edge cases.

## 2. Layers

```
┌────────────────────────────────────────────────────────────────────┐
│  L0  CLI / Scheduler                                                │
│      typer-based CLI, aiocron-based scheduler                       │
├────────────────────────────────────────────────────────────────────┤
│  L1  Orchestrator                                                   │
│      single source of truth for one session                         │
│      owns: agent, browser, cascade, kb, tracker, telegram           │
├────────────────────────────────────────────────────────────────────┤
│  L2  Reasoning Agent                                                │
│      OBSERVE → THINK → DECIDE → ACT → VERIFY loop                   │
│      uses cascade for THINK, kb for VERIFY                          │
├────────────────────────────────────────────────────────────────────┤
│  L3  Subsystems                                                     │
│      LLM Cascade | Browser (Patchright) | Jobs Source               │
│      Form Filler | Knowledge Base | Telegram Bot                    │
│      Output (Excel/SQLite) | Profile (Pydantic)                    │
├────────────────────────────────────────────────────────────────────┤
│  L4  Persistence                                                    │
│      ./data/user_profile.json    (your data)                        │
│      ./data/knowledge.sqlite     (learned patterns)                 │
│      ./data/applications.sqlite  (history)                          │
│      ./data/jobs_results.xlsx    (human-readable)                   │
│      ./data/chrome_profiles/     (browser state)                   │
│      ./logs/hybrid-applyer.jsonl (audit log)                        │
└────────────────────────────────────────────────────────────────────┘
```

## 3. The OBSERVE → THINK → DECIDE → ACT → VERIFY loop

```python
# Inside ReasoningAgent.process_one()
job = await source.read_job_details()                # OBSERVE
decision = await cascade.query(decide_prompt, ...)   # THINK
if not decision.should_apply:                         # DECIDE
    return SKIPPED
if mode == "hybrid":                                  # (human check)
    if not await telegram.ask_apply_approval(job):
        return SKIPPED
await source.click_apply_button()                     # ACT
result = await filler.fill_until_done(job)            # ACT
await kb.save_feedback(...)                           # VERIFY
await tracker.record(...)                             # VERIFY
```

The agent never trusts the cascade blindly. After every cascade call
the agent validates the JSON shape and falls back to a higher tier
on parse error. After every fill the agent re-reads the page state
to verify the field actually took the value.

## 4. LLM Cascade (the cost lever)

See [`LLM_BENCHMARK.md`](LLM_BENCHMARK.md) for the full model selection.
Short version: we route each query to the cheapest tier that can answer it.

| Tier | Model | Used for | $/1M in/out |
|---|---|---|---|
| 0 | Knowledge base | field label seen ≥ 2 times | $0.00 |
| 1 | Gemini 3 Flash | first-pass decisions + field analysis | $0.10 / $0.40 |
| 2 | DeepSeek V3.2 | complex multi-step reasoning | $0.14 / $0.28 |
| 3 | Gemini 3.1 Pro | open-ended "tell us about yourself" | $0.20 / $1.50 |
| 4 | Claude Sonnet 4.6 | vision fallback (only when image given) | $3.00 / $15.00 |

The cascade also **learns**: every cascade answer is `kb.maybe_save()`-ed.
A field seen twice becomes free on the third visit.

## 5. Anti-detection strategy

Patchright already covers most vectors (navigator.webdriver, CDP leaks,
canvas/WebGL fingerprints). On top of that we add:

- **Persistent Chrome profile** per browser instance (preserves cookies,
  localStorage, IndexedDB — looks like a returning user, not a fresh
  incognito session).
- **Jittered delays** — every `await random_delay()` samples from a
  distribution, not a fixed interval.
- **Daily quota** — caps total + per-source actions per day. Default
  40/day total, 15/day per source.
- **Human-like mouse + scroll** — Bezier curves, momentum scroll,
  Poisson-distributed typing speed (see `src/browser/anti_detect.py`).

TLS fingerprinting is **not** fixable from JS. If you need to scale
beyond personal use, you must move to managed infrastructure
(Browserless, Bright Data, etc.).

## 6. The hybrid Telegram control

The bot is a long-running companion, not a one-shot notifier.
It uses aiogram 3.x's FSM (finite state machine) to keep track of
which question the user is being asked, and exposes inline buttons
for the most common answers.

When the orchestrator needs user input (`ask_apply_approval`,
`ask_submit_approval`, `ask_field_value`), it:

1. Pushes a message with inline buttons to the user.
2. Stores a `PendingAsk` object with a future in `self._pending`.
3. Waits on that future, with a 10-minute timeout.
4. The dispatcher resolves the future when the user taps a button
   or types a message.

This is the cleanest pattern for hybrid human-in-the-loop agents in
async Python — see [`TELEGRAM_HYBRID.md`](TELEGRAM_HYBRID.md).

## 7. The knowledge base (the moat)

Every cascade answer is saved with the field label as key. On the
next visit, the cascade is short-circuited and the saved answer is
returned. The threshold (`KB_AUTO_ACCEPT_THRESHOLD`, default 2) means
we never auto-apply a first-time answer without seeing it work once.

The KB also tracks:
- `hits` per pattern (popularity)
- `confidence` per pattern (cascade confidence at save time)
- `cost_saved_usd` (running total of money not spent on cascade)

Over time, the KB captures your specific patterns — "for this company,
the years-of-experience field is a dropdown with options 0/1-2/3-5/6+"
and "the salary field always expects RAL in thousands".

## 8. Failure modes & how we handle them

| Failure | Detection | Response |
|---|---|---|
| CAPTCHA page | DOM check for hCaptcha/iframe | pause session, notify user |
| Login required | DOM check for session_key input | pause, ask user to log in |
| Modal won't close | 4 close strategies fail | ESC key, then skip job |
| Cascade parse error | `json.loads` raises | retry once at same tier, then escalate |
| Form step never advances | 8 steps without submit | abort, mark failed, move on |
| Browser crash | Playwright exception | restart browser, resume session |
| LinkedIn detection | `/checkpoint/` URL pattern | 30-min cooldown, notify user |
| Telegram token invalid | Bot returns 401 | log + disable bot, keep headless mode |

## 9. What V2 doesn't do (yet)

See [`KNOWLEDGE_GAPS.md`](KNOWLEDGE_GAPS.md) for the full list.
Short version: no Indeed/InfoJobs source yet, no parallel sessions,
no Docker, no mobile app, no hosted dashboard.
