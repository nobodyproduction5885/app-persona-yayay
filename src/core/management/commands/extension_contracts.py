"""Render registered extension contracts for operators and agents."""

from __future__ import annotations

import json

from django.core.management.base import BaseCommand

from core.extensions.contracts import iter_contracts


class Command(BaseCommand):
    help = "List registered extension contracts and their schemas."
    requires_system_checks: list[str] = []

    def add_arguments(self, parser) -> None:  # pragma: no cover - argparse plumbing
        parser.add_argument(
            "--format",
            choices=("table", "json"),
            default="table",
            help="Output format (human-readable table or JSON payload)",
        )

    def handle(self, *args, **options) -> None:
        fmt = options.get("format", "table")
        contracts = sorted(iter_contracts(), key=lambda handle: (handle.extension_key, handle.contract.name))

        if fmt == "json":
            payload = [handle.to_dict() for handle in contracts]
            self.stdout.write(json.dumps(payload, indent=2, sort_keys=True))
            return

        if not contracts:
            self.stdout.write(self.style.WARNING("No extension contracts registered."))
            return

        self.stdout.write(self.style.SUCCESS("Registered extension contracts:"))
        for handle in contracts:
            contract = handle.contract
            capability_label = ", ".join(contract.capabilities) if contract.capabilities else "-"
            owner = contract.owner or "-"
            self.stdout.write(
                f"  • {contract.name} (v{contract.version}) — {handle.extension_key}"
                f" | capabilities: {capability_label} | owner: {owner}"
            )
