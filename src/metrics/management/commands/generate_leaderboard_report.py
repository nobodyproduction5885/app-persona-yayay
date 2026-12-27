"""Emit persona leaderboard information for operational visibility."""

from __future__ import annotations

import json
from pathlib import Path
from collections.abc import Iterable
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from metrics.services import LeaderboardEntry, compute_persona_leaderboard


class Command(BaseCommand):
    """Generate a persona leaderboard report with optional JSON export."""

    help = "Generate a persona leaderboard report and optionally persist it as JSON."

    def add_arguments(self, parser):  # noqa: D401 - Django hook
        """Register command-line arguments for the leaderboard generator."""

        parser.add_argument(
            "--limit",
            type=int,
            default=5,
            help="Number of personas to include in the leaderboard (1-50).",
        )
        parser.add_argument(
            "--json",
            dest="json_path",
            help="Optional path to write the leaderboard payload as JSON.",
        )

    def handle(self, *args: Any, **options: Any):  # noqa: D401 - Django hook
        """Render the leaderboard to stdout and optionally to a JSON file."""

        limit = options.get("limit", 5)
        json_path = options.get("json_path")

        try:
            payload = compute_persona_leaderboard(limit=limit)
        except ValueError as exc:  # pragma: no cover - surfaced via CommandError
            raise CommandError(str(exc)) from exc

        self._emit_table(payload.entries)
        self.stdout.write("")
        self.stdout.write(f"Generated at: {payload.generated_at.isoformat()}")

        if json_path:
            self._write_json(payload.as_dict(), json_path)

    def _emit_table(self, entries: Iterable[LeaderboardEntry]) -> None:
        """Pretty-print leaderboard rows to the console."""

        if not entries:
            self.stdout.write(self.style.WARNING("No leaderboard entries available."))
            return

        header = f"{'Rank':<6}{'Persona':<24}{'Owner':<20}{'Points':>10}{'Rating':>10}{'Up':>6}{'Down':>6}"
        divider = "-" * len(header)

        self.stdout.write(self.style.MIGRATE_HEADING("Persona Leaderboard"))
        self.stdout.write(header)
        self.stdout.write(divider)

        for entry in entries:
            row = (
                f"{entry.rank:<6}{entry.persona_name:<24}{entry.owner_username:<20}"
                f"{entry.total_points:>10}{entry.average_rating:>10.2f}"
                f"{entry.total_upvotes:>6}{entry.total_downvotes:>6}"
            )
            self.stdout.write(row)

    def _write_json(self, payload: dict[str, Any], destination: str) -> None:
        """Persist the leaderboard payload as a JSON document."""

        path = Path(destination).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2)
        self.stdout.write(self.style.SUCCESS(f"Wrote leaderboard JSON to {path}"))
