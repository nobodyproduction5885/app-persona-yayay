#!/usr/bin/env python3
"""Developer utilities for quality gates and observability checks."""

from __future__ import annotations

import json
import argparse
import shutil
import subprocess
import sys
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import TextIO, TypedDict, cast


OPTIONAL_BINARIES = {"gitleaks"}
SNAPSHOT_PATH = Path("reports/observability/snapshot.json")
AUDIT_REPORT_DIR = Path("reports/audit")


class CommandSpecRequired(TypedDict):
    cmd: Sequence[str]


class CommandSpec(CommandSpecRequired, total=False):
    stdout: str | Path


CommandEntry = Sequence[str] | CommandSpec


def _ensure_pytest_cov() -> None:
    try:
        import importlib

        importlib.import_module("pytest_cov")
    except ModuleNotFoundError as exc:  # pragma: no cover - defensive guard
        raise SystemExit(
            "pytest-cov is required for coverage runs. Install requirements-dev or `pip install pytest-cov coverage`."
        ) from exc


def _coverage_steps(xml_path: str) -> list[CommandEntry]:
    return [
        [
            sys.executable,
            "-c",
            (
                "import importlib, sys;\n"
                "try:\n"
                "    importlib.import_module('pytest_cov')\n"
                "except ModuleNotFoundError as exc:\n"
                "    raise SystemExit('pytest-cov is required for coverage runs. Install requirements-dev or `pip install pytest-cov coverage`.')\n"
            ),
        ],
        [
            sys.executable,
            "-c",
            "from pathlib import Path; Path('reports/coverage').mkdir(parents=True, exist_ok=True)",
        ],
        [
            sys.executable,
            "-m",
            "pytest",
            "--cov=core",
            "--cov=yayay",
            "--cov-report=term-missing",
            f"--cov-report=xml:{xml_path}",
            "--cov-fail-under=85",
        ],
        {
            "cmd": [
                sys.executable,
                "-m",
                "coverage",
                "report",
                "--skip-covered",
            ],
            "stdout": "reports/coverage/summary.txt",
        },
    ]


MYPY_TARGETS = [
    "core/configuration.py",
    "core/observability",
    "core/extensions",
    "core/tests/test_metrics.py",
    "core/tests/test_tracing.py",
    "core/tests/test_extensions.py",
    "core/tests/test_observability_events.py",
    "core/tests/test_scaffold.py",
    "scripts/scaffold.py",
]


COMMANDS: dict[str, list[CommandEntry]] = {
    "setup": [
        [sys.executable, "-m", "pip", "install", "-r", "requirements.txt"],
        [sys.executable, "-m", "pip", "install", "-r", "requirements-dev.txt"],
        ["pre-commit", "install"],
    ],
    "qa": [
        [sys.executable, "-m", "ruff", "check", "core", "yayay", "scripts"],
        [
            sys.executable,
            "-m",
            "mypy",
            *MYPY_TARGETS,
        ],
        [sys.executable, "tools/todo_guard.py"],
        [sys.executable, "tools/changelog_guard.py"],
        *_coverage_steps("reports/coverage/qa.xml"),
    ],
    "observe": [
        [sys.executable, "manage.py", "check"],
        [sys.executable, "manage.py", "list_extensions"],
        [sys.executable, "manage.py", "list_collective_extensions"],
        {
            "cmd": [sys.executable, "manage.py", "extension_catalog", "--format", "json"],
            "stdout": "reports/observability/extension_catalog.json",
        },
        {
            "cmd": [sys.executable, "manage.py", "extension_contracts", "--format", "json"],
            "stdout": "reports/observability/extension_contracts.json",
        },
        {
            "cmd": [
                sys.executable,
                "manage.py",
                "collective_extension_catalog",
                "--format",
                "json",
            ],
            "stdout": "reports/observability/collectives_catalog.json",
        },
    ],
    "security": [
        [
            "bandit",
            "-q",
            "-r",
            "-s",
            "B101,B106",
            "core",
            "home",
            "users",
            "collectives",
            "content",
            "leveling",
            "metrics",
            "personas",
            "prompts",
            "social",
            "transactions",
            "yayay",
        ],
        ["gitleaks", "detect", "--no-banner", "--redact"],
    ],
    "coverage": _coverage_steps("reports/coverage/coverage.xml"),
    # agent-entrypoint: extend this metrics command when new audit surfaces are required.
    "metrics": [
        [
            sys.executable,
            "-m",
            "radon",
            "cc",
            "core",
            "yayay",
            "-s",
            "-a",
        ],
        [
            sys.executable,
            "-m",
            "pipdeptree",
            "--warn",
            "silence",
        ],
    ],
    "persona-observe": [
        [
            sys.executable,
            "-c",
            "from pathlib import Path; Path('reports/observability').mkdir(parents=True, exist_ok=True)",
        ],
        [
            sys.executable,
            "-m",
            "pytest",
            "personas/tests/test_forms.py",
            "personas/tests/test_extensions.py",
            "personas/tests/test_observability.py",
        ],
        {
            "cmd": [sys.executable, "manage.py", "observability_snapshot"],
            "stdout": "reports/observability/personas_snapshot.json",
        },
    ],
    "collectives-observe": [
        [
            sys.executable,
            "-c",
            "from pathlib import Path; Path('reports/observability').mkdir(parents=True, exist_ok=True)",
        ],
        [
            sys.executable,
            "-m",
            "pytest",
            "collectives/tests/test_health.py",
            "collectives/tests/test_extensions.py",
        ],
        [sys.executable, "manage.py", "list_collective_extensions"],
        {
            "cmd": [
                sys.executable,
                "manage.py",
                "collective_extension_catalog",
                "--format",
                "json",
            ],
            "stdout": "reports/observability/collectives_catalog.json",
        },
    ],
    "ci": [
        [sys.executable, "-m", "ruff", "check", "core", "yayay", "scripts"],
        [sys.executable, "-m", "mypy", *MYPY_TARGETS],
        [
            "bandit",
            "-q",
            "-r",
            "-s",
            "B101,B106",
            "core",
            "home",
            "users",
            "collectives",
            "content",
            "leveling",
            "metrics",
            "personas",
            "prompts",
            "social",
            "transactions",
            "yayay",
        ],
        ["gitleaks", "detect", "--no-banner", "--redact"],
        [sys.executable, "tools/todo_guard.py"],
        [sys.executable, "tools/changelog_guard.py"],
        *_coverage_steps("reports/coverage/ci.xml"),
    ],
    "extensions": [
        [sys.executable, "manage.py", "list_extensions"],
        {
            "cmd": [sys.executable, "manage.py", "extension_catalog", "--format", "json"],
            "stdout": "reports/observability/extension_catalog.json",
        },
        {
            "cmd": [sys.executable, "manage.py", "extension_contracts", "--format", "json"],
            "stdout": "reports/observability/extension_contracts.json",
        },
    ],
    "snapshot": [
        [
            sys.executable,
            "-c",
            "from pathlib import Path; Path('reports/observability').mkdir(parents=True, exist_ok=True)",
        ],
        {
            "cmd": [sys.executable, "manage.py", "observability_snapshot"],
            "stdout": SNAPSHOT_PATH,
        },
    ],
}


def _run(command: CommandEntry) -> None:
    stdout_path: Path | None = None
    if isinstance(command, dict):
        spec = cast(CommandSpec, command)
        cmd = spec["cmd"]
        stdout_raw = spec.get("stdout")
        if stdout_raw is not None:
            stdout_path = Path(stdout_raw)
    else:
        cmd = command

    executable = cmd[0]
    if shutil.which(executable) is None and executable != sys.executable:
        if executable in OPTIONAL_BINARIES:
            print(
                f"Skipping optional command '{executable}': not available",
                file=sys.stderr,
            )
            return
        raise SystemExit(
            f"Required command '{executable}' is not available. Install it or adjust your PATH."
        )
    stdout_handle: TextIO | None = None
    try:
        if stdout_path is not None:
            stdout_path.parent.mkdir(parents=True, exist_ok=True)
            stdout_handle = stdout_path.open("w", encoding="utf-8")
        result = subprocess.run(cmd, check=False, stdout=stdout_handle)
    finally:
        if stdout_handle is not None:
            stdout_handle.close()
    if result.returncode != 0:
        raise SystemExit(result.returncode)


def _run_with_timing(name: str, commands: Sequence[CommandEntry]) -> dict[str, float | str]:
    start = time.perf_counter()
    for command in commands:
        _run(command)
    duration = time.perf_counter() - start
    return {
        "name": name,
        "duration_seconds": round(duration, 3),
    }


def _audit_steps() -> list[tuple[str, list[CommandEntry]]]:
    return [
        ("qa", COMMANDS["qa"]),
        ("metrics", COMMANDS["metrics"]),
        ("observe", COMMANDS["observe"]),
        (
            "collectstatic",
            [[sys.executable, "manage.py", "collectstatic", "--noinput"]],
        ),
    ]


# agent-entrypoint: extend this audit pipeline with new inspection steps.
def run_audit() -> None:
    """Execute the end-to-end stewardship audit and capture timings."""

    AUDIT_REPORT_DIR.mkdir(parents=True, exist_ok=True)
    timings: list[dict[str, float | str]] = []
    total_start = time.perf_counter()

    for name, commands in _audit_steps():
        timings.append(_run_with_timing(name, commands))

    total_duration = time.perf_counter() - total_start
    payload = {
        "generated_at": datetime.now(UTC).isoformat(),
        "steps": timings,
        "total_duration_seconds": round(total_duration, 3),
    }
    (AUDIT_REPORT_DIR / "timings.json").write_text(
        json.dumps(payload, indent=2),
        encoding="utf-8",
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = tuple(COMMANDS.keys()) + ("audit",)
    parser.add_argument(
        "action",
        choices=actions,
        help="Command sequence to execute",
    )
    args = parser.parse_args(argv)

    if args.action == "audit":
        run_audit()
        return 0

    for command in COMMANDS[args.action]:
        _run(command)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
