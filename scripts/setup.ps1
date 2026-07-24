# ============================================================================
# setup.ps1 — Windows setup
# ============================================================================

$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot) | Set-Location ..

Write-Host "📦 Installing dependencies..." -ForegroundColor Cyan
$uv = Get-Command uv -ErrorAction SilentlyContinue
if ($uv) {
    uv venv
    uv pip install -e ".[dev]"
    $python = ".\.venv\Scripts\python.exe"
} else {
    python -m venv .venv
    .\.venv\Scripts\pip install -U pip
    .\.venv\Scripts\pip install -e ".[dev]"
    $python = ".\.venv\Scripts\python.exe"
}

Write-Host "🌐 Installing Chromium..." -ForegroundColor Cyan
& $python -m patchright install chromium

if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
    Write-Host "📝 Created .env — edit it with your keys" -ForegroundColor Yellow
} else {
    Write-Host "✅ .env already exists" -ForegroundColor Green
}

try {
    & $python -m pre_commit install
} catch {
    Write-Host "⚠️  pre-commit install skipped" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "✅ Setup complete!" -ForegroundColor Green
Write-Host ""
Write-Host "Next steps:"
Write-Host "  1. Edit .env with your OPENROUTER_API_KEY and TELEGRAM_*"
Write-Host "  2. Setup profile:    $python -m src.cli profile setup"
Write-Host "  3. Dry run:          $python -m src.cli run --mode dry --max-jobs 3"
Write-Host "  4. Headful:          $python -m src.cli run --mode headful --max-jobs 1"
Write-Host "  5. Hybrid:           $python -m src.cli run --mode hybrid --max-jobs 10"
