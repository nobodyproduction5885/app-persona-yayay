#!/usr/bin/env bash
set -euo pipefail

REPO="Nobodyworld/yayay"
RUN_CI=false
RUN_TRIAGE=false
WAIT=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --ci) RUN_CI=true; shift ;;
    --triage) RUN_TRIAGE=true; shift ;;
    --wait) WAIT=true; shift ;;
    *) echo "Unknown arg: $1"; exit 2 ;;
  esac
done

echo "Checking Actions permissions for $REPO..."
resp=$(gh api --method GET -H "Accept: application/vnd.github+json" "/repos/$REPO/actions/permissions")
enabled=$(echo "$resp" | jq -r '.enabled')

if [ "$enabled" != "true" ]; then
  echo "GitHub Actions are not enabled for $REPO. Please enable Actions in repository settings or run .github/admin/enable_actions_and_protect.ps1 as an admin."
  exit 1
fi

echo "Actions enabled. Dispatching workflows..."
gh workflow run runner-check.yml --repo $REPO

if [ "$RUN_CI" = true ]; then
  gh workflow run ci.yml --repo $REPO
fi

if [ "$RUN_TRIAGE" = true ]; then
  gh workflow run auto-pr-triage.yml --repo $REPO
fi

if [ "$WAIT" = true ]; then
  echo "Waiting a few seconds for runs to be scheduled..."
  sleep 3
  echo "View runs: https://github.com/$REPO/actions"
fi

echo "Done."
