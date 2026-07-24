#!/usr/bin/env bash
# ============================================================================
# auto_branch.sh — commit changes to a fresh `auto/YYYY-MM-DD-HHMM-slug` branch
#                  and push to origin. Opens a PR via the GitHub Action.
#
# Usage:
#   ./scripts/auto_branch.sh commit "fix: import error in cascade"
#   ./scripts/auto_branch.sh commit "feat: add Indeed source"
#   ./scripts/auto_branch.sh commit "wip" ""   # auto-generated slug
#   ./scripts/auto_branch.sh finish            # merge current auto/* into main (after CI green)
# ============================================================================

set -euo pipefail

BRANCH_RE='^auto/'

# ----------------------------------------------------------------- helpers

die() { echo "❌ $*" >&2; exit 1; }

slugify() {
    echo "$1" \
        | tr '[:upper:]' '[:lower:]' \
        | sed -E 's/[^a-z0-9]+/-/g' \
        | sed -E 's/^-+|-+$//g' \
        | cut -c1-50
}

# ----------------------------------------------------------------- actions

cmd_commit() {
    local message="${1:-wip}"
    local body="${2:-}"
    local slug
    slug=$(slugify "$message")
    [ -z "$slug" ] && slug="wip"

    local ts branch
    ts=$(date -u +%Y-%m-%d-%H%M)
    branch="auto/${ts}-${slug}"

    echo "🌿 Creating branch: $branch"
    git checkout -b "$branch"

    # Stage everything (respecting .gitignore)
    git add -A
    if git diff --cached --quiet; then
        die "No staged changes. Run after editing some files."
    fi

    # Commit
    if [ -n "$body" ]; then
        git commit -m "$message" -m "$body"
    else
        git commit -m "$message"
    fi

    # Push
    echo "⬆️  Pushing to origin/$branch"
    git push -u origin "$branch"

    # Trigger the workflow to open a PR
    if command -v gh >/dev/null 2>&1; then
        echo "🔀 Opening PR via gh CLI..."
        gh pr create --base main --head "$branch" \
            --title "$message" \
            --body "$(printf '🤖 Auto-branch session\n\n%s\n\nTriggered by: scripts/auto_branch.sh\nTimestamp: %s' "${body}" "$(date -u +%Y-%m-%dT%H:%M:%SZ)")" \
            --label "auto-branch" 2>/dev/null || echo "ℹ️  PR will be opened by the auto-branch workflow"
    else
        echo "ℹ️  gh CLI not found. The auto-branch workflow will open the PR on push."
    fi
}

cmd_finish() {
    local current
    current=$(git rev-parse --abbrev-ref HEAD)
    if [[ ! "$current" =~ $BRANCH_RE ]]; then
        die "Not on an auto/* branch. Current: $current"
    fi
    echo "🔀 Merging $current into main..."
    git checkout main
    git pull --ff-only
    git merge --no-ff "$current" -m "merge: auto-branch $current"
    git push origin main
    echo "✅ Merged and pushed."
}

# ----------------------------------------------------------------- entry

ACTION="${1:-help}"
shift || true

case "$ACTION" in
    commit)  cmd_commit "${1:-wip}" "${2:-}" ;;
    finish)  cmd_finish ;;
    help|--help|-h)
        grep '^#' "$0" | sed -E 's/^# ?//'
        ;;
    *) die "Unknown action: $ACTION. Use 'commit' or 'finish'." ;;
esac
