#!/usr/bin/env bash
# ============================================================================
# setup.sh — one-shot setup for fresh clones
# ============================================================================

set -euo pipefail

cd "$(dirname "$0")/.."

echo "📦 Installing dependencies (uv if available, else pip)..."
if command -v uv >/dev/null 2>&1; then
    uv venv
    uv pip install -e ".[dev]"
else
    python3 -m venv .venv
    .venv/bin/pip install -U pip
    .venv/bin/pip install -e ".[dev]"
fi

echo "🌐 Installing browsers (Patchright Chromium)..."
.venv/bin/patchright install chromium || python -m patchright install chromium

echo "📝 Setting up .env..."
if [ ! -f .env ]; then
    cp .env.example .env
    echo "⚠️  Edit .env with your keys:"
    echo "    - OPENROUTER_API_KEY (https://openrouter.ai/keys)"
    echo "    - TELEGRAM_BOT_TOKEN (from @BotFather)"
    echo "    - TELEGRAM_CHAT_ID (from @userinfobot)"
else
    echo "✅ .env already exists"
fi

echo "🪝 Installing pre-commit hooks..."
.venv/bin/pre-commit install || true

echo ""
echo "✅ Setup complete!"
echo ""
echo "Next steps:"
echo "  1. Edit .env with your keys"
echo "  2. Set up your profile:    .venv/bin/python -m src.cli profile setup"
echo "  3. First run:              .venv/bin/python -m src.cli run --mode dry --max-jobs 3"
echo "  4. Headful test:           .venv/bin/python -m src.cli run --mode headful --max-jobs 1"
echo "  5. Hybrid mode (Telegram): .venv/bin/python -m src.cli run --mode hybrid --max-jobs 10"
