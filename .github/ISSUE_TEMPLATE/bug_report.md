---
name: Bug report
about: Something is broken
title: "[BUG] "
labels: bug
---

## Describe the bug

A clear and concise description of what the bug is.

## To reproduce

Steps to reproduce the behavior:
1. `python -m src.cli run --mode ...`
2. Navigate to ...
3. See error

## Expected behavior

What you expected to happen.

## Actual behavior

What actually happened. Paste the full stack trace / log if available.

## Environment

- OS: [e.g. Windows 11, Ubuntu 24.04, macOS 15]
- Python version: [e.g. 3.12.4]
- Hybrid Applyer version: [e.g. 2.0.0]
- Patchright version: [run `pip show patchright`]
- Mode: [hybrid / headful / headless / dry]

## Configuration (sanitized)

<!-- Paste the relevant keys of your .env (DO NOT include actual values) -->

```
OPENROUTER_API_KEY=set
TELEGRAM_BOT_TOKEN=set
DAILY_QUOTA=40
...
```

## Additional context

Anything else that might help.
