#!/usr/bin/env bash
set -euo pipefail

# Dispatch CI-related workflows after Actions are enabled.
# Usage: ./scripts/dispatch_workflows.sh [--wait]

WAIT=false
if [ "${1-}" = "--wait" ]; then
  WAIT=true
fi

echo "Dispatching runner-check.yml..."
gh workflow run runner-check.yml

echo "Dispatching ci.yml..."
gh workflow run ci.yml

echo "Dispatching auto-pr-triage.yml..."
gh workflow run auto-pr-triage.yml

if [ "$WAIT" = true ]; then
  echo "Waiting for latest CI run to complete..."
  sleep 3
  ID=$(gh run list --workflow ci.yml --limit 1 --json databaseId -q '.[0].databaseId')
  if [ -n "$ID" ]; then
    gh run watch "$ID"
  else
    echo "No CI run found to watch."
  fi
fi
