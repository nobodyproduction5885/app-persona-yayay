"""Render the collectives extension catalog."""

from __future__ import annotations

import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from core.configuration import load_settings
from collectives.extensions import build_collective_catalog


class Command(BaseCommand):
    help = "Summarise configured and loaded collectives extensions."
    requires_system_checks: list[str] = []

    def add_arguments(self, parser) -> None:  # pragma: no cover - CLI wiring
        parser.add_argument(
            "--format",
            choices=("table", "json"),
            default="table",
            help="Output format (table or json)",
        )

    def handle(self, *args, **options) -> None:
        fmt = options.get("format", "table")
        settings_profile = getattr(settings, "settings_profile", None)
        if settings_profile is None:
            base_dir = Path(getattr(settings, "BASE_DIR", Path.cwd()))
            settings_profile = load_settings(base_dir)

        catalog = build_collective_catalog(settings_profile)

        if fmt == "json":
            payload = json.dumps(catalog.to_dict(), indent=2, sort_keys=True)
            self.stdout.write(payload)
            return

        self._render_table(catalog)

    def _render_table(self, catalog) -> None:
        if catalog.loaded:
            self.stdout.write(self.style.SUCCESS("Loaded collectives extensions:"))
            for record in catalog.loaded:
                sources = ", ".join(record.sources) if record.sources else "-"
                self.stdout.write(
                    f"  • {record.key} ({record.import_path}) v{record.version} [{sources}]"
                )
        else:
            self.stdout.write(self.style.WARNING("No collectives extensions loaded."))

        if catalog.configured:
            self.stdout.write("")
            self.stdout.write(self.style.NOTICE("Configured but not loaded:"))
            for record in catalog.configured:
                sources = ", ".join(record.sources) if record.sources else "-"
                self.stdout.write(f"  • {record.import_path} [{sources}]")

        if catalog.disabled:
            self.stdout.write("")
            tokens = ", ".join(catalog.disabled)
            self.stdout.write(
                self.style.WARNING(
                    f"Disabled collectives extensions tokens: {tokens}"
                )
            )
