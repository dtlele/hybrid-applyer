# logs/

JSONL audit logs. **Not** gitignored on purpose: you might want to
commit a redacted log for bug reports.

```
logs/
├── hybrid-applyer.jsonl       # every event, structured
├── errors.log                 # last-resort errors
└── audit/                     # (optional) per-session dumps
```

To tail: `tail -f logs/hybrid-applyer.jsonl | jq`
