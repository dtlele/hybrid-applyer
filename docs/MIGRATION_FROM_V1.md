# Migration from V1 (Linkedin-Applier / Linkedin Applyer)

> V1 is dead. Long live V2. This doc explains how to move your
> knowledge, profile, and history from the experimental prototypes
> into Hybrid Applyer V2.

## What V1 was

Two parallel experiments, both now deprecated:

- `Linkedin-Applier/` (no space) — ambitious, with reasoning engine
  and 4-level LLM cascade, but the intelligent_agent.py is a stub
  and the LLM cascade is over-engineered.
- `Linkedin Applyer/` (with space) — operational, with a working
  Playwright + Telegram polling, but linear pipeline (no
  self-recovery) and no scheduler.

V2 is the merger: best of both, properly modular, with a real
self-managing loop and a real knowledge base.

## What does NOT carry over (broken / abandoned in V1)

- ❌ **API keys in the repo.** `Linkedin Applyer/config/settings.py`
  had Telegram, Groq, Gemini, and OpenRouter keys in clear text
  committed to git. **Rotate all of them** before doing anything else.
  They are public.
- ❌ **The `Linkedin-Applier/intelligent_agent.py` stub.** V2 writes
  a proper reasoning agent from scratch.
- ❌ **The 4-level `llm_cascade.py` with separate SDK clients for
  each provider.** V2 uses OpenRouter as a single proxy and adds
  tier 0 (knowledge base) at the front.

## What DOES carry over (your data)

| V1 location | V2 location | How |
|---|---|---|
| `Linkedin Applyer/data/user_data.json` | `data/user_profile.json` | Manual: rename + reshape |
| `Linkedin Applyer/data/linkedin_knowledge.json` | `data/knowledge.sqlite` | Run `scripts/migrate_kb.py` (TODO) |
| `Linkedin Applyer/data/jobs_results.xlsx` | `data/jobs_results.xlsx` | Same format, same name |
| `Linkedin Applyer/data/chrome_profile/` | `data/chrome_profiles/default/` | Copy the folder |
| `Linkedin Applyer/config/prompts.py` | `config/prompts/*.yaml` | Manual port (YAML is easier to edit) |
| `Linkedin Applyer/config/decision_criteria` | `data/user_profile.json::red_flags + desired_role + skip_levels` | Move into profile |

## Step-by-step migration

### 1. Backup V1 first

```bash
cp -r "Linkedin Applyer/data" "Linkedin Applyer/data.v1.bak"
cp "Linkedin Applyer/config/settings.py" "Linkedin Applyer/settings.py.v1.bak"
```

### 2. Rotate all exposed API keys

- **Telegram** — @BotFather → /revoke → copy new token
- **OpenRouter** — https://openrouter.ai/keys → Revoke → new key
- **Groq** — https://console.groq.com/keys → Revoke
- **Gemini** — https://aistudio.google.com/apikey → Revoke

Add them to the new `hybrid-applyer/.env` (NOT `.env.example`).

### 3. Copy the Chrome profile

```bash
cp -r "Linkedin Applyer/data/chrome_profile" "hybrid-applyer/data/chrome_profiles/default"
```

This preserves your LinkedIn session cookies — no need to log in
again.

### 4. Reshape the user profile

V1's `user_data.json` had flat fields. V2's `user_profile.json`
uses a Pydantic model. Edit it by hand or run:

```bash
cd hybrid-applyer
python -m src.cli profile setup
```

### 5. Port the prompts

V1 had prompts in Python. V2 uses YAML. Copy the prompt *content*
from `config/prompts.py` into `config/prompts/decide.yaml`,
`fill_field.yaml`, `answer.yaml` (TODO files will be added in
V2.0.1).

### 6. Move the application history

The V1 `jobs_results.xlsx` has these columns:

| V1 column | V2 column | Notes |
|---|---|---|
| Timestamp | ts | same |
| Job Title | title | same |
| Company | company | same |
| Location | location | same |
| Type | application_type | renamed |
| Match Score | decision_score | renamed |
| Status | outcome | renamed (applied/failed/manual) |
| Motivo | decision_reason | renamed |
| Skills Match | (not stored) | drop |
| Link | url | renamed |
| Note | reason | renamed |

A migration script `scripts/migrate_xlsx.py` is TODO. For now,
open the V1 file in Excel and copy/paste into the new one after
running `python -m src.cli run --mode headful --max-jobs 1` to
create the V2 schema.

### 7. Port the decision criteria

V1 had `DECISION_CRITERIA` in `settings.py`. In V2, these are
split:

- `desired_role` → `data/user_profile.json::desired_role`
- `skip_levels_above` → `data/user_profile.json::red_flags`
- `location_accettata` → `data/user_profile.json::extra_questions["location"]`
- `livello_accettato` → derived from `desired_role` + `red_flags`

### 8. Test in dry mode first

```bash
make install
python -m src.cli run --mode dry --max-jobs 3
```

If that works, try headful on 1 job:

```bash
python -m src.cli run --mode headful --max-jobs 1
```

Then hybrid:

```bash
python -m src.cli run --mode hybrid --max-jobs 5
```

## What you should NOT migrate

- V1's `main.py` logic — it was a linear pipeline, the V2
  orchestrator replaces it entirely.
- V1's `llm.py` single-provider client — V2's cascade is the
  replacement, with a different signature.
- V1's `telegram_notifier.py` polling — V2 uses aiogram 3.x
  which is async-native, the polling pattern is different (and
  better).
- V1's `form_filler.py` heuristic field detector — V2's
  `SmartFormFiller` reads fields via Playwright `evaluate()`,
  not via CSS selectors (more robust to LinkedIn DOM changes).

## What if I just want to keep using V1?

Fine. V1 still works for what it does. But:

- LinkedIn will eventually break the V1 selectors
- You can't get the new features (KB, scheduler, multi-source)
- The exposed API keys are a security risk

Recommended: spin up V2 in dry mode, run 5 jobs to validate,
then commit and never look back.
