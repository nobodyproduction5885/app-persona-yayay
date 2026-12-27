#!/usr/bin/env python3
"""Bump the project version and scaffold changelog entries."""

from __future__ import annotations

import argparse
import datetime as dt
import re
from pathlib import Path

PYPROJECT = Path("pyproject.toml")
CHANGELOG = Path("CHANGELOG.md")


def _next_version(current: str, part: str) -> str:
    major, minor, patch = map(int, current.split("."))
    if part == "major":
        major += 1
        minor = 0
        patch = 0
    elif part == "minor":
        minor += 1
        patch = 0
    else:
        patch += 1
    return f"{major}.{minor}.{patch}"


def bump_pyproject(part: str) -> str:
    text = PYPROJECT.read_text(encoding="utf-8")
    match = re.search(r'version = "(?P<version>\d+\.\d+\.\d+)"', text)
    if not match:  # pragma: no cover - guardrail
        raise SystemExit("Unable to locate version in pyproject.toml")
    current = match.group("version")
    updated = _next_version(current, part)
    new_text = (
        text[: match.start("version")] + f'version = "{updated}"' + text[match.end("version") :]
    )
    PYPROJECT.write_text(new_text, encoding="utf-8")
    return updated


def scaffold_changelog(version: str) -> None:
    text = CHANGELOG.read_text(encoding="utf-8")
    marker = "## [Unreleased]"
    today = dt.date.today().isoformat()
    insertion = (
        f"## [{version}] - {today}\n"
        "### Added\n- _pending_\n\n"
        "### Changed\n- _pending_\n\n"
        "### Fixed\n- _pending_\n\n"
    )
    CHANGELOG.write_text(text.replace(marker, f"{marker}\n\n{insertion}", 1), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "part",
        choices=["major", "minor", "patch"],
        help="Portion of the semantic version to increment",
    )
    args = parser.parse_args()
    new_version = bump_pyproject(args.part)
    scaffold_changelog(new_version)
    print(f"Bumped version to {new_version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
