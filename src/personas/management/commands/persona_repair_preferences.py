"""Management command to repair invalid persona preferences."""

from django.core.management.base import BaseCommand
from django.conf import settings

from personas.models import Persona
from core.timezones import is_supported_timezone


class Command(BaseCommand):
    """Repair invalid persona preferences like unsupported timezones."""

    help = "Repair invalid persona preferences such as unsupported timezones"

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show what would be repaired without making changes",
        )
        parser.add_argument(
            "--verbose",
            action="store_true",
            help="Show detailed output for each repair",
        )

    def handle(self, *args, **options):
        """Execute the repair workflow."""
        dry_run = options["dry_run"]
        verbose = options["verbose"]

        self.stdout.write("Starting persona preference repair...")

        # Check timezone validity
        invalid_timezones = []
        for persona in Persona.objects.all():
            if not is_supported_timezone(persona.timezone):
                invalid_timezones.append(persona)

        if invalid_timezones:
            self.stdout.write(
                f"Found {len(invalid_timezones)} personas with invalid timezones"
            )

            for persona in invalid_timezones:
                if verbose:
                    self.stdout.write(
                        f"  Persona '{persona.name}' (ID: {persona.id}) has invalid timezone: '{persona.timezone}'"
                    )

                if not dry_run:
                    # Repair by setting to default timezone
                    persona.timezone = settings.TIME_ZONE
                    persona.save()
                    if verbose:
                        self.stdout.write(
                            f"    Repaired: set timezone to '{settings.TIME_ZONE}'"
                        )
        else:
            self.stdout.write("No invalid timezones found")

        # Check for other potential issues (pronouns validation could be added here)
        # For now, pronouns are free-form text, so no validation needed

        if dry_run:
            self.stdout.write("Dry run completed - no changes made")
        else:
            self.stdout.write("Persona preference repair completed")