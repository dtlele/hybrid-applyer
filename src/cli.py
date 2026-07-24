"""CLI entry point for Hybrid Applyer.

Examples:
    hybrid-applyer run                        # hybrid mode (Telegram + headless)
    hybrid-applyer run --mode headful         # visible browser
    hybrid-applyer run --mode dry --max-jobs 3  # pipeline test, no browser
    hybrid-applyer profile setup              # interactive profile wizard
    hybrid-applyer stats                      # show today's stats
    hybrid-applyer kb stats                   # show knowledge base stats
    hybrid-applyer scheduler start            # start cron scheduler
"""

from __future__ import annotations

import asyncio
import sys

import typer
from rich.console import Console
from rich.panel import Panel

from src import __version__
from src.core.config import get_settings
from src.core.logger import configure_logging, get_logger

app = typer.Typer(
    name="hybrid-applyer",
    help="🤖 Self-managing hybrid AI agent for job applications",
    no_args_is_help=True,
    rich_markup_mode="rich",
    add_completion=False,
)

console = Console()
profile_app = typer.Typer(help="Manage your user profile")
scheduler_app = typer.Typer(help="Manage the auto-run scheduler")
kb_app = typer.Typer(help="Inspect the knowledge base")

app.add_typer(profile_app, name="profile")
app.add_typer(scheduler_app, name="scheduler")
app.add_typer(kb_app, name="kb")


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"[bold cyan]hybrid-applyer[/] v{__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        False, "--version", "-v", callback=_version_callback, is_eager=True
    ),
) -> None:
    """Hybrid Applyer — see sub-commands."""


@app.command()
def run(
    mode: str = typer.Option(
        "hybrid", "--mode", "-m", help="Run mode: hybrid, headful, headless, dry"
    ),
    max_jobs: int | None = typer.Option(
        None, "--max-jobs", "-n", help="Max jobs to process (overrides config)"
    ),
    keywords: str | None = typer.Option(
        None, "--keywords", "-k", help="Search keywords (overrides config)"
    ),
    location: str | None = typer.Option(
        None, "--location", "-l", help="Search location (overrides config)"
    ),
    source: str | None = typer.Option(
        None, "--source", "-s", help="Single job source: linkedin, indeed, internal"
    ),
    quiet: bool = typer.Option(False, "--quiet", "-q", help="Reduce output"),
    reset_equity: bool = typer.Option(
        False, "--reset-equity", help="Clear today's daily quota counter"
    ),
) -> None:
    """🚀 Start a job-application session."""
    settings = get_settings()
    configure_logging(level=settings.log_level, quiet=quiet)
    log = get_logger("cli.run")

    log.info("starting_session", mode=mode, max_jobs=max_jobs)

    if reset_equity:
        from src.core.quota import reset_daily_quota

        reset_daily_quota()
        log.info("daily_quota_reset")

    # Defer to async orchestrator
    from src.orchestrator import Orchestrator

    async def _run() -> int:
        orch = Orchestrator(
            mode=mode,
            max_jobs=max_jobs,
            keywords_override=keywords,
            location_override=location,
            source_override=source,
        )
        return await orch.run()

    try:
        rc = asyncio.run(_run())
        sys.exit(rc)
    except KeyboardInterrupt:
        console.print("\n[yellow]⚠️  Interrupted by user[/]")
        sys.exit(130)


@app.command()
def stats() -> None:
    """📊 Show today's application stats."""
    from src.output.tracker import Tracker

    t = Tracker()
    s = t.get_daily_stats()
    console.print(
        Panel(
            f"Applied:    [green]{s.applied}[/]\n"
            f"Failed:     [red]{s.failed}[/]\n"
            f"Pending:    [yellow]{s.pending}[/]\n"
            f"LLM cost:   [cyan]${s.llm_cost_usd:.4f}[/]\n"
            f"KB hits:    [magenta]{s.kb_hits}[/] (saved ${s.kb_cost_saved_usd:.4f})",
            title="📈 Today's Stats",
        )
    )


# ---- profile sub-commands ----


@profile_app.command("setup")
def profile_setup() -> None:
    """🧑 Interactive profile setup wizard."""
    from src.profile.user_data import ProfileWizard

    ProfileWizard().run_interactive()


@profile_app.command("show")
def profile_show() -> None:
    """👀 Show current profile (sanitized)."""
    from src.profile.user_data import load_profile

    p = load_profile()
    console.print_json(data=p.model_dump(exclude={"cv_text", "api_keys"}, mode="json"))


# ---- scheduler sub-commands ----


@scheduler_app.command("start")
def scheduler_start() -> None:
    """⏰ Start the cron-style auto-run scheduler (foreground)."""
    from src.scheduler.cron import run_scheduler

    asyncio.run(run_scheduler())


# ---- kb sub-commands ----


@kb_app.command("stats")
def kb_stats() -> None:
    """🧠 Show knowledge-base stats."""
    from src.knowledge.base import KnowledgeBase

    kb = KnowledgeBase()
    s = kb.get_stats()
    console.print(
        Panel(
            f"Patterns:     [cyan]{s.total_patterns}[/]\n"
            f"Field hits:   [green]{s.field_hits}[/]\n"
            f"Question hits:[green]{s.question_hits}[/]\n"
            f"Selector hits:[green]{s.selector_hits}[/]\n"
            f"Cost saved:   [yellow]${s.cost_saved_usd:.4f}[/]\n"
            f"Last update:  {s.last_updated_iso}",
            title="🧠 Knowledge Base",
        )
    )


if __name__ == "__main__":
    app()
