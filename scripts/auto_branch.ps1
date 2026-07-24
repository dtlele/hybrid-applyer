# ============================================================================
# auto_branch.ps1 — Windows version of scripts/auto_branch.sh
#
# Usage:
#   .\scripts\auto_branch.ps1 commit "fix: import error"
#   .\scripts\auto_branch.ps1 finish
# ============================================================================

[CmdletBinding()]
param(
    [Parameter(Position=0, Mandatory=$true)]
    [ValidateSet('commit', 'finish', 'help')]
    [string]$Action,

    [Parameter(Position=1)]
    [string]$Message = 'wip',

    [Parameter(Position=2)]
    [string]$Body = ''
)

$ErrorActionPreference = 'Stop'

function Slugify([string]$s) {
    $s = $s.ToLower()
    $s = [regex]::Replace($s, '[^a-z0-9]+', '-')
    $s = [regex]::Replace($s, '^-+|-+$', '')
    if ($s.Length -gt 50) { $s = $s.Substring(0, 50) }
    return $s
}

if ($Action -eq 'help') {
    Get-Content $MyInvocation.MyCommand.Path | Select-String '^#' | ForEach-Object { $_.Line -replace '^# ?', '' }
    exit 0
}

if ($Action -eq 'commit') {
    if (-not (Test-Path .git)) { Write-Error "❌ Not a git repository."; exit 1 }

    $slug = Slugify $Message
    if (-not $slug) { $slug = 'wip' }
    $ts = Get-Date -Format 'yyyy-MM-dd-HHmm'
    $branch = "auto/${ts}-${slug}"

    Write-Host "🌿 Creating branch: $branch" -ForegroundColor Cyan
    git checkout -b $branch

    git add -A
    $status = git status --porcelain
    if (-not $status) { Write-Error "❌ No staged changes."; exit 1 }

    if ($Body) {
        git commit -m $Message -m $Body
    } else {
        git commit -m $Message
    }

    Write-Host "⬆️  Pushing to origin/$branch" -ForegroundColor Cyan
    git push -u origin $branch

    $gh = Get-Command gh -ErrorAction SilentlyContinue
    if ($gh) {
        Write-Host "🔀 Opening PR via gh CLI..." -ForegroundColor Cyan
        & gh pr create --base main --head $branch `
            --title $Message `
            --body "🤖 Auto-branch session`n`n$Body`n`nTriggered by: scripts/auto_branch.ps1" `
            --label "auto-branch" 2>$null
    } else {
        Write-Host "ℹ️  gh CLI not found. The auto-branch workflow will open the PR on push." -ForegroundColor Yellow
    }
}

if ($Action -eq 'finish') {
    $current = git rev-parse --abbrev-ref HEAD
    if ($current -notlike 'auto/*') {
        Write-Error "❌ Not on an auto/* branch. Current: $current"
        exit 1
    }
    Write-Host "🔀 Merging $current into main..." -ForegroundColor Cyan
    git checkout main
    git pull --ff-only
    git merge --no-ff $current -m "merge: auto-branch $current"
    git push origin main
    Write-Host "✅ Merged and pushed." -ForegroundColor Green
}
