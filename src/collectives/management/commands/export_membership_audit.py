"""Management command to export collective membership audit entries."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandParser
from django.db.models import QuerySet
from django.utils import timezone

from collectives.models import CollectiveMembershipAudit


class Command(BaseCommand):
    help = "Export collective membership audit entries for compliance reviews."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--limit",
            type=int,
            default=20,
            help="Maximum number of audit rows to export (default: 20).",
        )
        parser.add_argument(
            "--collective",
            type=int,
            help="Filter by collective primary key.",
        )
        parser.add_argument(
            "--member",
            type=int,
            help="Filter by member (user) primary key.",
        )
        parser.add_argument(
            "--actor",
            type=int,
            help="Filter by actor (user) primary key.",
        )
        parser.add_argument(
            "--since",
            type=str,
            help=(
                "Only include audit entries created on or after the provided ISO-8601 timestamp "
                "(e.g. 2025-02-20T12:00:00Z)."
            ),
        )
        parser.add_argument(
            "--format",
            choices=("table", "json"),
            default="table",
            help="Output format for the export (default: table).",
        )
        parser.add_argument(
            "--output",
            type=str,
            help="Optional file path for JSON exports.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        queryset = self._build_queryset(options)
        limit = max(int(options.get("limit") or 20), 1)
        audits = list(queryset[:limit])

        fmt = options.get("format", "table")
        if fmt == "json":
            payload = [self._serialize(audit) for audit in audits]
            output_path = options.get("output")
            if output_path:
                path = Path(output_path)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(payload, indent=2, default=str))
                self.stdout.write(self.style.SUCCESS(f"Wrote {len(payload)} audit rows to {path}"))
            else:
                self.stdout.write(json.dumps(payload, indent=2, default=str))
            return

        if not audits:
            self.stdout.write("No audit entries match the provided filters.")
            return

        header = f"{'Timestamp':<22} | {'Collective':<20} | {'Member':<15} | {'Actor':<15} | Action"
        self.stdout.write(header)
        self.stdout.write("-" * len(header))
        for audit in audits:
            actor = audit.actor.username if audit.actor else "system"
            row = (
                f"{audit.created_at:%Y-%m-%d %H:%M:%S} | "
                f"{audit.collective.name:<20} | "
                f"{audit.member.username:<15} | "
                f"{actor:<15} | "
                f"{audit.action}"
            )
            self.stdout.write(row)

    def _build_queryset(self, options: dict[str, Any]) -> QuerySet[CollectiveMembershipAudit]:
        queryset = CollectiveMembershipAudit.objects.select_related("collective", "member", "actor")
        collective = options.get("collective")
        if collective is not None:
            queryset = queryset.filter(collective_id=int(collective))
        member = options.get("member")
        if member is not None:
            queryset = queryset.filter(member_id=int(member))
        actor = options.get("actor")
        if actor is not None:
            queryset = queryset.filter(actor_id=int(actor))
        since_raw = options.get("since")
        if since_raw:
            try:
                parsed = self._parse_timestamp(since_raw)
            except ValueError as exc:  # pragma: no cover - defensive guard
                raise SystemExit(str(exc)) from exc
            queryset = queryset.filter(created_at__gte=parsed)
        return queryset

    def _parse_timestamp(self, value: str) -> datetime:
        try:
            if value.endswith("Z"):
                value = value[:-1] + "+00:00"
            parsed = datetime.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("Unable to parse --since timestamp; use ISO-8601 format.") from exc
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed

    def _serialize(self, audit: CollectiveMembershipAudit) -> dict[str, Any]:
        return {
            "id": audit.pk,
            "collective": {
                "id": audit.collective_id,
                "name": audit.collective.name,
            },
            "member": {
                "id": audit.member_id,
                "username": audit.member.username,
            },
            "actor": (
                {"id": audit.actor_id, "username": audit.actor.username} if audit.actor else None
            ),
            "action": audit.action,
            "old_role": audit.old_role,
            "new_role": audit.new_role,
            "metadata": audit.metadata,
            "request_id": audit.request_id,
            "created_at": audit.created_at.isoformat(),
        }
