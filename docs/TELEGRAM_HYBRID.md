# Telegram Hybrid Mode

> How the Telegram bot is wired into the agent loop, and how to
> extend it.

## 1. Why aiogram 3.x

After the 2026 survey of Python Telegram libraries:

| Library | Stars | Async | FSM | Verdict |
|---|---|---|---|---|
| `python-telegram-bot` 22.x | 23k | ✅ | ✅ | More mature, but verbose |
| `aiogram` 3.x | 3.8k | ✅ | ✅ | **Async-native, cleaner, FSM out of the box** |
| `pyTelegramBotAPI` | 8k | ❌ | ❌ | Sync-only, no good for asyncio |

We picked **aiogram 3.x** because:
- It's the only library that doesn't fight asyncio
- FSM (finite state machine) is built in, perfect for our "ask user" flow
- Magic filters (`F.text`, `F.callback_data == "apply_yes"`) keep the
  handler code short
- Type hints everywhere — plays well with mypy

## 2. The hybrid pattern

The bot is **not** a one-shot notifier. It's a long-running companion
that the orchestrator talks to via two interfaces:

### 2.1 Notifications (orchestrator → user)

```python
await telegram.notify_session_start(...)
await telegram.notify_job_decision(job, decision)
await telegram.notify_application_result(job, result)
await telegram.notify_error("...")
```

These are fire-and-forget. They just push a message to your chat.

### 2.2 Asks (orchestrator → user → orchestrator)

```python
approved = await telegram.ask_apply_approval(job, decision)
ok = await telegram.ask_submit_approval(job)
```

These block the orchestrator until the user responds, with a
configurable timeout (default 10 minutes).

## 3. How the ask pattern works under the hood

```python
# 1. Orchestrator calls ask
future = asyncio.Future()
self._pending[chat_id] = PendingAsk(kind="apply", payload={...}, future=future)
await self._bot.send_message(chat_id, text=..., reply_markup=inline_kb)

# 2. User taps "✅ Applica" → Telegram sends callback_query
# 3. Dispatcher's _on_callback handler fires:
pending = self._pending.pop(chat_id, None)
if pending and not pending.future.done():
    pending.future.set_result({"text": "apply_yes", "kind": "callback"})

# 4. Orchestrator's await wakes up with the answer
result = await asyncio.wait_for(future, timeout=600)
```

This is the cleanest pattern for "wait for human input" in asyncio
because it doesn't require the orchestrator to be a Telegram handler
itself — the bot is decoupled and can be started/stopped independently.

## 4. Available commands

| Command | What it does |
|---|---|
| `/start` | Verify auth + show welcome |
| `/run [N]` | Start a session of N jobs (or default from config) |
| `/pause` | Pause the current session |
| `/resume` | Resume after pause |
| `/stats` | Today's applications + LLM cost + KB savings |
| `/kb` | Knowledge-base stats |
| `/search <query>` | Add a custom search query to the queue |
| `/source list` | List active job sources |
| `/source add <name> <url>` | Add a custom job source (e.g. internal ATS) |
| `/profile` | Show your user profile |
| `/help` | Command reference |

## 5. Inline keyboard conventions

Every ask uses 1-3 buttons, always with these conventions:

- ✅ / Yes — green, "do the thing"
- ❌ / No — red, "skip"
- ✏️ / Edit — yellow, "let me type a custom answer"

Buttons must fit on a single row when possible. For longer lists
(3+ options) we use a 2-row layout.

## 6. Adding a new ask

To add a new "ask the user" point in the agent loop:

```python
# 1. In src/telegram/bot.py
async def ask_cover_letter_review(self, draft: str) -> str:
    """Show the draft cover letter + let the user edit it."""
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Keep as is", callback_data="cover_keep")],
        [InlineKeyboardButton(text="✏️ I'll type a new one", callback_data="cover_edit")],
        [InlineKeyboardButton(text="⏭️ Skip this question", callback_data="cover_skip")],
    ])
    return await self._ask("cover_letter", {
        "text": f"📝 <b>Draft cover letter</b>\n\n<code>{draft}</code>\n\nKeep, edit, or skip?",
        "kb": kb,
    })

# 2. In src/form_filler/smart_filler.py
draft = await question_handler.answer(question, job)
if settings.mode == "hybrid":
    choice = await telegram.ask_cover_letter_review(draft)
    if choice == "cover_edit":
        draft = await telegram.ask_field_value("Type the new cover letter:")
    elif choice == "cover_skip":
        draft = ""
```

## 7. Bot security

The bot is **single-user** by default: only the chat ID in
`TELEGRAM_CHAT_ID` can interact. To allow multiple users (e.g. family
members), add their chat IDs to `TELEGRAM_AUTHORIZED_IDS` (comma-separated).

Unknown users get no response (silent drop) — no information leak.

## 8. Troubleshooting

- **Bot doesn't reply to /start** — your `TELEGRAM_BOT_TOKEN` is wrong.
  Revoke it via @BotFather and create a new one.
- **Bot replies but you get "unauthorized"** — your `TELEGRAM_CHAT_ID`
  is wrong. DM @userinfobot to get the right one.
- **Inline buttons don't show up** — old Telegram client. Update.
- **Bot misses the second message in a row** — known aiogram 3 bug
  with long-polling. Restart the bot.
