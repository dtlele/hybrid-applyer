# data/

This directory is **gitignored**. It holds all runtime state:

```
data/
├── user_profile.json          # your profile (Pydantic, JSON)
├── knowledge.sqlite           # learned field/question/selector patterns
├── applications.sqlite        # every application attempt, ever
├── jobs_results.xlsx          # human-readable history (Excel)
├── chrome_profiles/           # persistent Chromium sessions per profile
│   └── default/
├── .daily_quota.json          # daily action counter (auto-managed)
├── cover_letter.md            # template, if you use one
└── cv.pdf                     # your CV (uploaded to forms)
```

Don't commit any of it. The `.gitignore` at the repo root already
excludes everything in this directory except this README.
