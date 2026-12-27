"""List registered collectives extensions."""

from __future__ import annotations

from django.core.management.base import BaseCommand

from collectives.extensions import get_collective_extension_handles


class Command(BaseCommand):
    help = "List registered collectives extensions and their metadata."
    requires_system_checks: list[str] = []

    def handle(self, *args, **options) -> None:
        handles = get_collective_extension_handles()
        if not handles:
            self.stdout.write(self.style.WARNING("No collectives extensions registered."))
            return

        for handle in handles:
            sources = ", ".join(handle.manifest.sources)
            suffix = f" [{sources}]" if sources else ""
            self.stdout.write(
                self.style.SUCCESS(
                    f"{handle.key} :: {handle.name} (v{handle.version}){suffix}"
                )
            )
            if handle.description:
                self.stdout.write(f"    {handle.description}")
            self.stdout.write(f"    import: {handle.manifest.import_path}")
