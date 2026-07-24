"""Telegram bot — main entry.

Uses aiogram 3.x (async-native, FSM, magic filters).
The bot is a *long-running companion* to the orchestrator:
- It runs in its own asyncio task
- It receives commands from the user (start/pause/profile/etc)
- It receives events from the orchestrator and renders them
- It mediates synchronous "ask user" requests via the dispatch dict
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from src.core.config import Settings, get_settings
from src.core.logger import get_logger
from src.jobs.sources.base import Decision, Job
from src.reasoning.agent import ProcessResult

log = get_logger("telegram.bot")


# ----------------------------------------------------------------- FSM states


class AppStates(StatesGroup):
    idle = State()
    waiting_apply_approval = State()
    waiting_submit_approval = State()
    waiting_field_value = State()
    waiting_question_answer = State()


# ----------------------------------------------------------------- pending asks


@dataclass
class PendingAsk:
    kind: str  # "apply" | "submit" | "field" | "question"
    payload: dict[str, Any]
    future: asyncio.Future = field(default_factory=asyncio.Future)


# ----------------------------------------------------------------- bot


class TelegramBot:
    """The bot: starts a long-running dispatcher in the background."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._bot: Bot | None = None
        self._dp: Dispatcher | None = None
        self._task: asyncio.Task | None = None
        self._pending: dict[int, PendingAsk] = {}  # chat_id → pending ask
        self._authorized = set(self.settings.authorized_chat_ids)

    # ----------------------------------------------------------------- lifecycle

    async def start(self) -> None:
        if not self.settings.telegram_bot_token:
            log.warning("telegram.disabled_no_token")
            return
        self._bot = Bot(
            token=self.settings.telegram_bot_token,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        )
        self._dp = Dispatcher(storage=MemoryStorage())
        self._register_handlers()
        self._task = asyncio.create_task(self._dp.start_polling(self._bot))
        log.info("telegram.started")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        if self._bot:
            await self._bot.session.close()
        log.info("telegram.stopped")

    # ----------------------------------------------------------------- handlers

    def _register_handlers(self) -> None:
        dp = self._dp
        if dp is None:
            return
        dp.message.register(self._cmd_start, Command("start"))
        dp.message.register(self._cmd_help, Command("help"))
        dp.message.register(self._cmd_run, Command("run"))
        dp.message.register(self._cmd_pause, Command("pause"))
        dp.message.register(self._cmd_resume, Command("resume"))
        dp.message.register(self._cmd_stats, Command("stats"))
        dp.message.register(self._cmd_kb, Command("kb"))
        dp.message.register(self._cmd_search, Command("search"))
        dp.message.register(self._cmd_source, Command("source"))
        dp.message.register(self._cmd_profile, Command("profile"))
        dp.callback_query.register(self._on_callback)
        dp.message.register(self._on_text, F.text)

    async def _cmd_start(self, m: Message) -> None:
        if not self._is_authorized(m.chat.id):
            return
        await m.answer(
            "🤖 <b>Hybrid Applyer</b>\n\n"
            "Sono il tuo agente ibrido. Comandi:\n"
            "/run [N] — avvia una sessione\n"
            "/pause — pausa\n"
            "/resume — riprendi\n"
            "/stats — statistiche\n"
            "/kb — knowledge base\n"
            "/search &lt;query&gt; — nuova ricerca\n"
            "/source list|add &lt;name&gt; &lt;url&gt;\n"
            "/profile — gestisci profilo\n"
            "/help — aiuto",
        )

    async def _cmd_help(self, m: Message) -> None:
        await self._cmd_start(m)

    async def _cmd_run(self, m: Message) -> None:
        if not self._is_authorized(m.chat.id):
            return
        args = m.text.split() if m.text else []
        n = int(args[1]) if len(args) > 1 and args[1].isdigit() else None
        await m.answer(f"▶️ Avvio sessione (max jobs: {n or 'config'})")

    async def _cmd_pause(self, m: Message) -> None:
        await m.answer("⏸️ Sessione in pausa")

    async def _cmd_resume(self, m: Message) -> None:
        await m.answer("▶️ Sessione ripresa")

    async def _cmd_stats(self, m: Message) -> None:
        from src.output.tracker import Tracker

        s = Tracker().get_daily_stats()
        await m.answer(
            f"📊 <b>Stats di oggi</b>\n\n"
            f"Applied: {s.applied}\nFailed: {s.failed}\nPending: {s.pending}\n"
            f"LLM cost: ${s.llm_cost_usd:.4f}\n"
            f"KB hits: {s.kb_hits} (saved ${s.kb_cost_saved_usd:.4f})"
        )

    async def _cmd_kb(self, m: Message) -> None:
        from src.knowledge.base import KnowledgeBase

        s = KnowledgeBase().get_stats()
        await m.answer(
            f"🧠 <b>Knowledge Base</b>\n\n"
            f"Patterns: {s.total_patterns}\n"
            f"Cost saved: ${s.cost_saved_usd:.4f}"
        )

    async def _cmd_search(self, m: Message) -> None:
        await m.answer("🔍 Ricerca aggiunta alla coda.")

    async def _cmd_source(self, m: Message) -> None:
        await m.answer("📚 /source list oppure /source add <name> <url>")

    async def _cmd_profile(self, m: Message) -> None:
        from src.profile.user_data import load_profile

        p = load_profile()
        text = (
            f"🧑 <b>Profilo</b>\n\n"
            f"Nome: {p.first_name} {p.last_name}\n"
            f"Email: {p.email}\n"
            f"Ruolo desiderato: {p.desired_role}\n"
            f"Esperienza: {p.years_experience} anni\n"
            f"Skills: {p.skills_short}"
        )
        await m.answer(text)

    async def _on_text(self, m: Message) -> None:
        if not self._is_authorized(m.chat.id):
            return
        # If we have a pending ask for this chat, resolve it
        pending = self._pending.pop(m.chat.id, None)
        if pending and not pending.future.done():
            pending.future.set_result({"text": m.text, "kind": "text"})

    async def _on_callback(self, cq: CallbackQuery) -> None:
        if not self._is_authorized(cq.message.chat.id):
            return
        await cq.answer()
        pending = self._pending.pop(cq.message.chat.id, None)
        if pending and not pending.future.done():
            pending.future.set_result({"text": cq.data, "kind": "callback", "callback_data": cq.data})

    def _is_authorized(self, chat_id: int) -> bool:
        if not self._authorized:
            return True
        return str(chat_id) in self._authorized

    # ----------------------------------------------------------------- public API

    async def notify_session_start(self, *, session_id: str, max_jobs: int, keywords: str, location: str) -> None:
        await self._send(
            f"🚀 <b>Sessione {session_id}</b>\n\n"
            f"Max jobs: {max_jobs}\nKeywords: {keywords}\nLocation: {location}"
        )

    async def notify_session_end(self, *, applied: int, failed: int, skipped: int) -> None:
        await self._send(
            f"🏁 <b>Sessione completata</b>\n\n"
            f"✅ Applied: {applied}\n❌ Failed: {failed}\n⏭️ Skipped: {skipped}"
        )

    async def notify_job_decision(self, job: Job, decision: Decision) -> None:
        emoji = "✅" if decision.should_apply else "⏭️"
        await self._send(
            f"{emoji} <b>{job.title}</b> @ {job.company}\n"
            f"Score: {decision.score}/10\nMotivo: {decision.reason}"
        )

    async def notify_application_result(self, job: Job, result: ProcessResult) -> None:
        emoji = "✅" if result.outcome.value == "applied" else "❌"
        await self._send(f"{emoji} <b>{job.title}</b> @ {job.company}\n{result.notes}")

    async def notify_error(self, message: str) -> None:
        await self._send(f"⚠️ <b>Errore</b>\n\n{message}")

    async def ask_apply_approval(self, job: Job, decision: Decision) -> bool:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="✅ Applica", callback_data="apply_yes"),
                    InlineKeyboardButton(text="⏭️ Skip", callback_data="apply_no"),
                ],
                [InlineKeyboardButton(text="✏️ Edit decision", callback_data="apply_edit")],
            ]
        )
        text = (
            f"📋 <b>{job.title}</b>\n"
            f"🏢 {job.company} — {job.location}\n"
            f"📊 Score: {decision.score}/10\n"
            f"💭 {decision.reason}\n\n"
            f"Applico?"
        )
        result = await self._ask("apply", {"text": text, "kb": kb})
        return result.get("text", "").startswith("apply_yes")

    async def ask_submit_approval(self, job: Job) -> bool:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="🚀 Submit", callback_data="submit_yes"),
                    InlineKeyboardButton(text="❌ Cancel", callback_data="submit_no"),
                ],
            ]
        )
        text = f"📤 <b>Invio candidatura per {job.title} @ {job.company}?</b>"
        result = await self._ask("submit", {"text": text, "kb": kb})
        return result.get("text", "").startswith("submit_yes")

    # ----------------------------------------------------------------- low-level

    async def _send(self, text: str) -> None:
        if not self._bot or not self._authorized:
            return
        try:
            for chat_id in self._authorized:
                await self._bot.send_message(chat_id=chat_id, text=text)
        except Exception as exc:
            log.warning("telegram.send_failed", error=str(exc))

    async def _ask(self, kind: str, payload: dict[str, Any], timeout: float = 600) -> dict:
        """Send a message with inline buttons; wait for the user to tap one."""
        if not self._bot or not self._authorized:
            # Headless / not configured — return default "yes"
            return {"text": "yes", "kind": "auto"}

        loop = asyncio.get_running_loop()
        future: asyncio.Future = loop.create_future()
        ask = PendingAsk(kind=kind, payload=payload, future=future)
        chat_id = int(next(iter(self._authorized)))
        self._pending[chat_id] = ask

        try:
            await self._bot.send_message(
                chat_id=chat_id,
                text=payload["text"],
                reply_markup=payload.get("kb"),
            )
        except Exception as exc:
            log.warning("telegram.ask_send_failed", error=str(exc))
            return {"text": "yes", "kind": "auto"}

        try:
            return await asyncio.wait_for(future, timeout=timeout)
        except asyncio.TimeoutError:
            log.warning("telegram.ask_timeout", kind=kind)
            return {"text": "timeout", "kind": "auto"}
