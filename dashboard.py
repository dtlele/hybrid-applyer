"""Mini dashboard Tkinter per Hybrid Applyer.

Lanciare con:  python dashboard.py
(o dall'elenco app Start-menu, vedi scripts/install_dashboard_shortcut.ps1)

Zero dipendenze esterne (usa solo tkinter, built-in in Python).
Mostra stato live + bottoni rapidi per le azioni più comuni.
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import scrolledtext, ttk
from typing import Any

# Make src/ importable
ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT / "src"))

from src.core.config import get_settings  # noqa: E402
from src.knowledge.base import KnowledgeBase  # noqa: E402
from src.output.tracker import Tracker  # noqa: E402

APP_TITLE = "Hybrid Applyer — Dashboard"
REFRESH_MS = 5_000


class Dashboard:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("900x600")
        self.root.minsize(700, 500)

        # State
        self.settings = get_settings()
        self.log_queue: queue.Queue[str] = queue.Queue()
        self._building = False

        # Layout: top = status grid, middle = buttons, bottom = log
        self._build_layout()
        self._start_log_pump()
        self._refresh_status()
        self.root.after(REFRESH_MS, self._refresh_status)

    # -------------------------------------------------------------- layout

    def _build_layout(self) -> None:
        self._building = True
        try:
            # Top: status
            status_frame = ttk.LabelFrame(self.root, text="Status")
            status_frame.pack(fill="x", padx=8, pady=(8, 4))

            self.status_vars: dict[str, tk.StringVar] = {}
            for i, (key, label) in enumerate(
                [
                    ("linkedin", "LinkedIn login"),
                    ("browser", "Browser status"),
                    ("kb", "Knowledge base"),
                    ("today", "Today's stats"),
                    ("cost", "LLM cost (today)"),
                    ("env", ".env config"),
                ]
            ):
                ttk.Label(status_frame, text=label + ":").grid(
                    row=i // 3, column=(i % 3) * 2, padx=4, pady=2, sticky="w"
                )
                var = tk.StringVar(value="…")
                self.status_vars[key] = var
                ttk.Label(status_frame, textvariable=var, foreground="white").grid(
                    row=i // 3, column=(i % 3) * 2 + 1, padx=4, pady=2, sticky="w"
                )

            # Middle: action buttons
            btn_frame = ttk.LabelFrame(self.root, text="Actions")
            btn_frame.pack(fill="x", padx=8, pady=4)

            buttons = [
                ("▶️ Run session", self._on_run, "accent"),
                ("⏸️ Pause", self._on_pause, None),
                ("⏹️ Stop", self._on_stop, "danger"),
                ("📊 Stats", self._on_stats, None),
                ("🧠 KB stats", self._on_kb, None),
                ("👤 Profile", self._on_profile, None),
                ("🌐 Open browser (headful)", self._on_browser, None),
                ("🔍 Find LinkedIn login", self._on_find_login, None),
                ("📝 Edit .env", self._on_edit_env, None),
                ("📁 Open data folder", self._on_open_data, None),
                ("🔄 Refresh", self._refresh_status, None),
            ]
            for i, (label, cmd, style) in enumerate(buttons):
                b = ttk.Button(btn_frame, text=label, command=cmd)
                if style == "accent":
                    pass  # default style
                elif style == "danger":
                    pass  # default style
                b.grid(row=i // 5, column=i % 5, padx=4, pady=4, sticky="ew")
            for col in range(5):
                btn_frame.columnconfigure(col, weight=1)

            # Bottom: log
            log_frame = ttk.LabelFrame(self.root, text="Log")
            log_frame.pack(fill="both", expand=True, padx=8, pady=(4, 8))

            self.log_text = scrolledtext.ScrolledText(
                log_frame, height=12, bg="#1a1a1a", fg="#d0d0d0", font=("Consolas", 9)
            )
            self.log_text.pack(fill="both", expand=True, padx=4, pady=4)
            self.log_text.insert("end", "Dashboard ready.\n")
            self.log_text.config(state="disabled")
        finally:
            self._building = False

    # -------------------------------------------------------------- status

    def _refresh_status(self) -> None:
        def _worker() -> None:
            try:
                statuses = self._collect_status()
                self.root.after(0, lambda: self._apply_status(statuses))
            except Exception as exc:
                self.root.after(0, lambda: self._log(f"[status error] {exc}"))

        threading.Thread(target=_worker, daemon=True).start()
        if not self._building:
            self.root.after(REFRESH_MS, self._refresh_status)

    def _collect_status(self) -> dict[str, str]:
        out: dict[str, str] = {}

        # LinkedIn login check
        out["linkedin"] = self._check_linkedin_session()

        # Browser status: any Patchright/Chromium running?
        out["browser"] = self._check_browser_running()

        # Knowledge base
        try:
            kb = KnowledgeBase()
            s = kb.get_stats()
            out["kb"] = f"{s.total_patterns} patterns, ${s.cost_saved_usd:.4f} saved"
        except Exception as e:
            out["kb"] = f"⚠️ {e}"

        # Today's stats
        try:
            t = Tracker()
            st = t.get_daily_stats()
            out["today"] = (
                f"✅ {st.applied} applied, ❌ {st.failed} failed, "
                f"⏭️ {st.pending} pending, KB hits {st.kb_hits}"
            )
            out["cost"] = f"${st.llm_cost_usd:.4f} (KB saved ${st.kb_cost_saved_usd:.4f})"
        except Exception as e:
            out["today"] = f"⚠️ {e}"
            out["cost"] = "—"

        # .env
        env_path = Path(".env")
        if env_path.exists():
            content = env_path.read_text(encoding="utf-8")
            keys_set = sum(1 for line in content.splitlines() if "=" in line and not line.strip().startswith("#") and "REPLACE" not in line)
            keys_total = sum(1 for line in content.splitlines() if "=" in line and not line.strip().startswith("#"))
            out["env"] = f"✅ {keys_set}/{keys_total} keys set"
        else:
            out["env"] = "❌ .env missing (cp .env.example .env)"

        return out

    def _check_linkedin_session(self) -> str:
        """Read li_at cookie from any of the Chrome profiles."""
        try:
            base = Path(os.environ["LOCALAPPDATA"]) / "Google" / "Chrome" / "User Data"
            for prof in ["Default", "Profile 2", "Profile 4"]:
                cookies = base / prof / "Network" / "Cookies"
                if not cookies.exists():
                    continue
                # Try read-only shared mode (Windows)
                import sqlite3
                try:
                    db = sqlite3.connect(f"file:{cookies}?mode=ro", uri=True)
                    cur = db.cursor()
                    cur.execute(
                        "SELECT length(encrypted_value) FROM cookies "
                        "WHERE host_key LIKE '%linkedin%' AND name='li_at'"
                    )
                    row = cur.fetchone()
                    db.close()
                    if row and row[0] > 50:
                        return f"✅ logged in (profile: {prof}, li_at {row[0]}B)"
                except Exception:
                    continue
            return "❌ no LinkedIn cookies found (close Chrome to scan)"
        except Exception as exc:
            return f"⚠️ {exc}"

    def _check_browser_running(self) -> str:
        """Detect any chromium.exe / chrome.exe processes that look like us."""
        try:
            import subprocess
            result = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq chrome.exe"],
                capture_output=True, text=True, timeout=5,
            )
            n = sum(1 for line in result.stdout.splitlines() if "chrome.exe" in line.lower())
            result2 = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq chromium.exe"],
                capture_output=True, text=True, timeout=5,
            )
            n2 = sum(1 for line in result2.stdout.splitlines() if "chromium.exe" in line.lower())
            total = n + n2
            if total == 0:
                return "— no browser running"
            return f"🌐 {total} browser process(es) running"
        except Exception as exc:
            return f"⚠️ {exc}"

    def _apply_status(self, statuses: dict[str, str]) -> None:
        for key, val in statuses.items():
            if key in self.status_vars:
                # Color code
                color = "white"
                if "❌" in val:
                    color = "#ff6b6b"
                elif "✅" in val:
                    color = "#51cf66"
                elif "⚠️" in val:
                    color = "#ffd43b"
                elif "🌐" in val:
                    color = "#74c0fc"
                self.status_vars[key].set(val)
                # Update color via direct widget access
                # (we set the label color via configure)
                # Find the label that uses this var
                for child in self.root.winfo_children():
                    pass  # tkinter doesn't expose direct linkage; we accept single color

    # -------------------------------------------------------------- log pump

    def _start_log_pump(self) -> None:
        def _pump() -> None:
            try:
                while True:
                    msg = self.log_queue.get_nowait()
                    self._append_log(msg)
            except queue.Empty:
                pass
            self.root.after(200, _pump)

        self.root.after(200, _pump)

    def _append_log(self, msg: str) -> None:
        self.log_text.config(state="normal")
        self.log_text.insert("end", msg + "\n")
        # Keep last 500 lines
        line_count = int(self.log_text.index("end-1c").split(".")[0])
        if line_count > 500:
            self.log_text.delete("1.0", f"{line_count - 500}.0")
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    def _log(self, msg: str) -> None:
        self.log_queue.put(msg)

    # -------------------------------------------------------------- actions

    def _spawn(self, cmd: list[str], cwd: Path | None = None) -> None:
        def _run() -> None:
            try:
                self._log(f"$ {' '.join(cmd)}")
                proc = subprocess.run(
                    cmd,
                    cwd=cwd or ROOT,
                    capture_output=True,
                    text=True,
                    timeout=120,
                    env={**os.environ, "PYTHONUNBUFFERED": "1"},
                )
                if proc.stdout:
                    for line in proc.stdout.splitlines():
                        self._log(line)
                if proc.stderr:
                    for line in proc.stderr.splitlines():
                        self._log(f"[stderr] {line}")
                self._log(f"[exit code {proc.returncode}]")
            except subprocess.TimeoutExpired:
                self._log("[timeout after 120s]")
            except Exception as exc:
                self._log(f"[error] {exc}")

        threading.Thread(target=_run, daemon=True).start()

    def _on_run(self) -> None:
        n = self.settings.max_jobs_per_session
        self._log(f"--- Starting run (max {n} jobs) ---")
        self._spawn(["python", "-m", "src.cli", "run", "--max-jobs", str(n)])

    def _on_pause(self) -> None:
        self._log("--- Pause signal sent (orchestrator checks between jobs) ---")
        Path("data/.pause").touch()
        self._log("(created data/.pause)")

    def _on_stop(self) -> None:
        self._log("--- Stop signal sent ---")
        Path("data/.stop").touch()
        self._log("(created data/.stop — orchestrator exits cleanly)")

    def _on_stats(self) -> None:
        self._spawn(["python", "-m", "src.cli", "stats"])

    def _on_kb(self) -> None:
        self._spawn(["python", "-m", "src.cli", "kb", "stats"])

    def _on_profile(self) -> None:
        self._spawn(["python", "-m", "src.cli", "profile", "show"])

    def _on_browser(self) -> None:
        self._log("--- Opening browser (headful, max 1 job) ---")
        self._spawn(["python", "scripts/smoke_test_browser.py"])

    def _on_find_login(self) -> None:
        self._log("--- Scanning Chrome profiles for LinkedIn login ---")
        self._spawn(["python", "scripts/check_linkedin_login.py", "--check-only"])

    def _on_edit_env(self) -> None:
        env = Path(".env")
        if not env.exists():
            env.write_text(Path(".env.example").read_text(encoding="utf-8"))
            self._log("Created .env from .env.example")
        os.startfile(str(env.absolute()))  # Windows-specific
        self._log(f"Opened {env.absolute()} in default editor")

    def _on_open_data(self) -> None:
        data = (ROOT / "data").absolute()
        data.mkdir(exist_ok=True)
        os.startfile(str(data))
        self._log(f"Opened {data}")


def main() -> int:
    root = tk.Tk()
    try:
        # Pick a dark theme on Windows
        style = ttk.Style()
        if "vista" in style.theme_names():
            style.theme_use("vista")
    except Exception:
        pass
    Dashboard(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
