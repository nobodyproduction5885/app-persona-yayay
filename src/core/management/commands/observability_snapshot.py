"""Management command for exporting the observability snapshot."""

from __future__ import annotations

import json

from django.core.management.base import BaseCommand

from core.observability.snapshot import collect_snapshot


class Command(BaseCommand):
    help = "Emit the observability snapshot as JSON for automation tooling."

    def handle(self, *args, **options) -> None:
        snapshot = collect_snapshot()
        payload = json.dumps(snapshot.to_dict(), indent=2, sort_keys=True)
        self.stdout.write(payload)

