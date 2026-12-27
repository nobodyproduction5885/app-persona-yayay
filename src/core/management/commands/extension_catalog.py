"""Management command that renders the extension catalog."""

from __future__ import annotations

import json

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from core.configuration import load_settings
from core.extensions.catalog import build_catalog


class Command(BaseCommand):
    help = "Render a structured summary of declared, discovered, and active extensions."
    requires_system_checks: list[str] = []

    def add_arguments(self, parser) -> None:  # pragma: no cover - argument parsing
        parser.add_argument(
            "--format",
            choices=("table", "json"),
            default="table",
            help="Output format (table for human readable, json for machine consumption)",
        )

    def handle(self, *args, **options) -> None:
        fmt = options.get("format", "table")
        settings_profile = getattr(settings, "settings_profile", None)
        if settings_profile is None:
            base_dir = Path(getattr(settings, "BASE_DIR", Path.cwd()))
            settings_profile = load_settings(base_dir)

        catalog = build_catalog(settings_profile)

        if fmt == "json":
            payload = json.dumps(catalog.to_dict(), indent=2, sort_keys=True)
            self.stdout.write(payload)
            return

        self._render_table(catalog)

    def _render_table(self, catalog) -> None:
        def _manifest_row(manifest) -> str:
            sources = ", ".join(manifest.sources) if manifest.sources else "-"
            return f"{manifest.label} :: {manifest.import_path} [{sources}]"

        if catalog.effective:
            self.stdout.write(self.style.SUCCESS("Active extensions:"))
            for manifest in catalog.effective:
                self.stdout.write(f"  • {_manifest_row(manifest)}")
        else:
            self.stdout.write(self.style.WARNING("No active extensions registered."))

        if catalog.declared:
            self.stdout.write("")
            self.stdout.write(self.style.NOTICE("Declared (settings):"))
            for manifest in catalog.declared:
                self.stdout.write(f"  • {_manifest_row(manifest)}")

        if catalog.discovered:
            self.stdout.write("")
            self.stdout.write(self.style.NOTICE("Discovered (entry points):"))
            for manifest in catalog.discovered:
                self.stdout.write(f"  • {_manifest_row(manifest)}")

        if catalog.suppressed:
            self.stdout.write("")
            self.stdout.write(self.style.WARNING("Suppressed extensions:"))
            for entry in catalog.suppressed:
                sources = ", ".join(entry.sources) if entry.sources else "-"
                self.stdout.write(f"  • {entry.identifier} [{sources}] — {entry.reason}")

        if catalog.unused_disable_tokens:
            self.stdout.write("")
            tokens = ", ".join(catalog.unused_disable_tokens)
            self.stdout.write(
                self.style.WARNING(
                    f"Unused EXTENSIONS_DISABLE tokens (did not match any manifest): {tokens}"
                )
            )

