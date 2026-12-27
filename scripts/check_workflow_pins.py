"""Validate GitHub Actions workflow supply-chain invariants."""

from __future__ import annotations

import re
import sys
from pathlib import Path

WORKFLOWS_DIR = Path(".github/workflows")
USES_PATTERN = re.compile(r"^\s*(?:-\s*)?uses:\s*([^@\s]+)@([^\s#]+)(?:\s+#\s*(.+))?\s*$")
FULL_SHA_PATTERN = re.compile(r"^[0-9a-f]{40}$")


def validate_workflow(path: Path) -> list[str]:
    """Return supply-chain policy violations for one workflow file."""

    text = path.read_text(encoding="utf-8")
    errors: list[str] = []

    if "permissions:" not in text:
        errors.append(f"{path}: missing explicit permissions block")

    for line_number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if "uses:" not in stripped:
            continue

        if stripped.startswith("uses: ./") or stripped.startswith("- uses: ./"):
            continue

        match = USES_PATTERN.match(line)
        if not match:
            errors.append(f"{path}:{line_number}: malformed external uses reference")
            continue

        action, ref, version_comment = match.groups()
        if not FULL_SHA_PATTERN.fullmatch(ref):
            errors.append(
                f"{path}:{line_number}: {action}@{ref} must use a full 40-character commit SHA"
            )
        if not version_comment or not version_comment.strip():
            errors.append(f"{path}:{line_number}: pinned action must retain a version comment")

    return errors


def main() -> int:
    """Validate every checked-in YAML workflow."""

    workflow_paths = sorted((*WORKFLOWS_DIR.glob("*.yml"), *WORKFLOWS_DIR.glob("*.yaml")))
    if not workflow_paths:
        print(f"No workflows found under {WORKFLOWS_DIR}", file=sys.stderr)
        return 1

    errors = [error for path in workflow_paths for error in validate_workflow(path)]
    if errors:
        print("Workflow pin validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print(f"Validated {len(workflow_paths)} workflows: external actions are SHA-pinned.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
