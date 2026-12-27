"""Verify TODO/FIXME annotations include priority and effort metadata."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
VALID = re.compile(r"\b(TODO|FIXME)\(P(?:\d|[A-Za-z]),\s*(?:\d+|[A-Za-z]+)[dhmw]?\):")


def _tracked_files() -> list[Path]:
    result = subprocess.run(["git", "ls-files"], check=True, text=True, capture_output=True)
    files: list[Path] = []
    for line in result.stdout.splitlines():
        path = Path(line)
        if path.suffix in {".png", ".jpg", ".jpeg", ".gif", ".ico"}:
            continue
        files.append(path)
    return files


def _lint_file(path: Path) -> list[tuple[int, str]]:
    try:
        content = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return []
    errors: list[tuple[int, str]] = []
    for lineno, line in enumerate(content.splitlines(), start=1):
        if "TODO" not in line and "FIXME" not in line:
            continue
        if "TODO(P" in line or "FIXME(P" in line:
            if not VALID.search(line):
                errors.append((lineno, line.strip()))
            continue
        if "TODO(" in line or "FIXME(" in line:
            errors.append((lineno, line.strip()))
    return errors


def main() -> int:
    files = _tracked_files()
    violations: list[tuple[Path, int, str]] = []
    for path in files:
        problems = _lint_file(ROOT / path)
        for lineno, snippet in problems:
            violations.append((path, lineno, snippet))

    if violations:
        for path, lineno, snippet in violations:
            print(f"{path}:{lineno}: {snippet}", file=sys.stderr)
        print(
            "Use TODO(Px, Nd): or FIXME(Px, Nd): annotations to record priority and effort.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover - manual execution only
    raise SystemExit(main())
