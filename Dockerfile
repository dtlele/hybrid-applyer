FROM mcr.microsoft.com/playwright/python:v1.49.0-jammy

WORKDIR /app

# System deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    git curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN playwright install chromium

# App
COPY src/ ./src/
COPY config/ ./config/
COPY docs/ ./docs/
COPY pyproject.toml ./
COPY Makefile ./

# Runtime dirs
RUN mkdir -p data logs

ENV PYTHONUNBUFFERED=1
ENV MODE=hybrid

# Health check
HEALTHCHECK --interval=60s --timeout=10s --start-period=30s --retries=3 \
    CMD python -c "from src.core.config import get_settings; get_settings()" || exit 1

# Default: dry run (override CMD in compose)
CMD ["python", "-m", "src.cli", "run", "--mode", "dry", "--max-jobs", "3"]
