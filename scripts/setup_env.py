#!/usr/bin/env python3
"""Create a .env file from .env.example, with safe placeholders.

Run:  python scripts/setup_env.py
"""

from __future__ import annotations

from pathlib import Path


def main() -> int:
    env_path = Path(".env")
    example_path = Path(".env.example")
    if not example_path.exists():
        print("❌ .env.example not found. Are you in the project root?")
        return 1
    if env_path.exists():
        resp = input(".env already exists. Overwrite? [y/N]: ").strip().lower()
        if resp != "y":
            print("Aborted.")
            return 0
    env_path.write_text(example_path.read_text(encoding="utf-8"))
    print(f"✅ Created {env_path.absolute()}")
    print()
    print("Next steps:")
    print("  1. Open .env in your editor (use the dashboard button 'Edit .env')")
    print("  2. Set at least:")
    print("       OPENROUTER_API_KEY  (https://openrouter.ai/keys)")
    print("       TELEGRAM_BOT_TOKEN  (from @BotFather)")
    print("       TELEGRAM_CHAT_ID    (from @userinfobot)")
    print("  3. ⚠️  ROTATE the 4 leaked keys from the legacy V1 repos BEFORE using V2")
    print("  4. Use the dashboard button 'Find LinkedIn login' to import your Chrome session")
    print("  5. Use the dashboard button 'Open browser (headful)' to verify everything works")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
