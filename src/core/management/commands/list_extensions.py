"""Management command listing registered extensions."""

from __future__ import annotations

from django.core.management.base import BaseCommand

from core.extensions import get_extension_handles


class Command(BaseCommand):
    help = "List registered extensions and their metadata."
    requires_system_checks: list[str] = []

    def handle(self, *args, **options):
        handles = get_extension_handles()
        if not handles:
            self.stdout.write(self.style.WARNING("No extensions registered."))
            return

        for handle in handles:
            extension = handle.instance
            sources = ", ".join(handle.manifest.sources)
            source_suffix = f" [{sources}]" if sources else ""
            self.stdout.write(
                self.style.SUCCESS(
                    f"{extension.key} :: {extension.name} (v{extension.version}){source_suffix}"
                )
            )
            if extension.description:
                self.stdout.write(f"    {extension.description}")
            self.stdout.write(f"    import: {handle.manifest.import_path}")
