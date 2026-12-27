"""Release helper to bump versions and scaffold changelog/release notes."""

from __future__ import annotations

import argparse
import datetime as _dt
import re
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Iterable

ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = ROOT / "pyproject.toml"
CHANGELOG = ROOT / "CHANGELOG.md"
RELEASE_NOTES = ROOT / "RELEASE_NOTES.md"
VERSION_FILE = ROOT / "VERSION"

_VERSION_PATTERN = re.compile(r"^\d+\.\d+\.\d+(?:[.-][0-9A-Za-z]+)?$")
_VERSION_LINE = re.compile(r'^(version\s*=\s*")(?P<value>[^\"]+)("\s*)$', re.MULTILINE)


@dataclass(slots=True)
class PlannedChange:
    path: Path
    description: str
    new_content: str


def _validate_version(version: str) -> str:
    if not _VERSION_PATTERN.match(version):
        raise ValueError(f"Version '{version}' is not valid semantic versioning")
    return version


def _update_pyproject(version: str, original: str) -> tuple[str, str]:
    match = _VERSION_LINE.search(original)
    if not match:
        raise RuntimeError("Could not locate version field in pyproject.toml")
    updated = _VERSION_LINE.sub(f"\\g<1>{version}\\g<3>", original, count=1)
    return "Set project version", updated


def _update_changelog(version: str, date: str, original: str) -> tuple[str, str]:
    lines = original.splitlines()
    try:
        anchor_index = lines.index("## [Unreleased]")
    except ValueError as exc:  # pragma: no cover - guard for altered formatting
        raise RuntimeError("CHANGELOG.md is missing an '## [Unreleased]' section") from exc

    insert_at = len(lines)
    for idx in range(anchor_index + 1, len(lines)):
        if lines[idx].startswith("## ["):
            insert_at = idx
            break

    block = [
        "",
        f"## [{version}] - {date}",
        "### Added",
        "- _Document key additions._",
        "### Changed",
        "- _Summarise behavioural changes._",
        "### Fixed",
        "- _Capture bug fixes or regressions._",
        "### Removed",
        "- _List removals or deprecations._",
    ]

    new_lines = lines[:insert_at] + block + lines[insert_at:]
    return "Inserted release stub", "\n".join(new_lines) + "\n"


def _update_release_notes(version: str, date: str, original: str) -> tuple[str, str]:
    lines = original.splitlines()
    if lines and lines[-1] != "":
        lines.append("")
    block = [
        f"## {version} - {date}",
        "### Highlights",
        "- _Add highlights for this release._",
        "### Upgrade Steps",
        "1. _Enumerate required upgrade actions._",
        "### Breaking Changes",
        "- _List breaking changes or state 'None.'",
        "### Verification Checklist",
        "- _Document verification commands._",
        "",
    ]
    new_lines = lines + block
    return "Appended release notes stub", "\n".join(new_lines)


def plan_changes(version: str, date: str) -> list[PlannedChange]:
    changes: list[PlannedChange] = []

    pyproject_text = PYPROJECT.read_text(encoding="utf-8")
    desc, updated = _update_pyproject(version, pyproject_text)
    changes.append(PlannedChange(PYPROJECT, desc, updated))

    changelog_text = CHANGELOG.read_text(encoding="utf-8")
    desc, updated = _update_changelog(version, date, changelog_text)
    changes.append(PlannedChange(CHANGELOG, desc, updated))

    notes_text = RELEASE_NOTES.read_text(encoding="utf-8")
    desc, updated = _update_release_notes(version, date, notes_text)
    changes.append(PlannedChange(RELEASE_NOTES, desc, updated))

    version_payload = f"{version}\n"
    changes.append(PlannedChange(VERSION_FILE, "Write VERSION file", version_payload))
    return changes


def apply_changes(changes: Iterable[PlannedChange], *, dry_run: bool) -> None:
    for change in changes:
        original = change.path.read_text(encoding="utf-8") if change.path.exists() else ""
        if original == change.new_content:
            print(f"No updates required for {change.path}")
            continue
        if dry_run:
            print(f"[dry-run] {change.description} -> {change.path}")
        else:
            change.path.write_text(change.new_content, encoding="utf-8")
            print(f"Updated {change.path}: {change.description}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="Semantic version to apply (e.g., 0.3.0)")
    parser.add_argument(
        "--date",
        default=_dt.date.today().isoformat(),
        help="Release date in ISO format (defaults to today)",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Persist changes instead of performing a dry run",
    )
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(None if argv is None else list(argv))

    try:
        version = _validate_version(args.version)
    except ValueError as exc:
        parser.error(str(exc))

    try:
        _dt.date.fromisoformat(args.date)
    except ValueError as exc:
        parser.error(f"Invalid date '{args.date}': {exc}")

    changes = plan_changes(version, args.date)
    apply_changes(changes, dry_run=not args.apply)

    if not args.apply:
        print("Dry run complete – re-run with --apply to modify files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
