"""Tests for persona management commands."""

import pytest
from django.core.management import call_command
from django.test import TestCase

from personas.models import Persona
from users.models import User


class PersonaRepairPreferencesCommandTest(TestCase):
    """Test the persona_repair_preferences management command."""

    def setUp(self):
        """Set up test data."""
        self.user = User.objects.create_user(
            username="testuser", email="test@example.com", password="testpass"
        )

    def test_command_with_valid_timezones(self):
        """Test command handles valid timezones correctly."""
        # Create persona with valid timezone
        persona = Persona.objects.create(
            user=self.user,
            name="Test Persona",
            description="Test description",
            timezone="UTC"
        )

        # Run command in dry-run mode
        call_command("persona_repair_preferences", dry_run=True)

        # Persona should remain unchanged
        persona.refresh_from_db()
        self.assertEqual(persona.timezone, "UTC")

    def test_command_repairs_invalid_timezone(self):
        """Test command repairs invalid timezones."""
        # Create persona with invalid timezone
        persona = Persona.objects.create(
            user=self.user,
            name="Test Persona",
            description="Test description",
            timezone="Invalid/Timezone"
        )

        # Run command (not dry-run)
        call_command("persona_repair_preferences")

        # Persona should be repaired
        persona.refresh_from_db()
        self.assertEqual(persona.timezone, "UTC")  # Default timezone

    def test_command_dry_run_does_not_change_data(self):
        """Test dry-run mode doesn't modify data."""
        # Create persona with invalid timezone
        persona = Persona.objects.create(
            user=self.user,
            name="Test Persona",
            description="Test description",
            timezone="Invalid/Timezone"
        )

        # Run command in dry-run mode
        call_command("persona_repair_preferences", dry_run=True)

        # Persona should remain unchanged
        persona.refresh_from_db()
        self.assertEqual(persona.timezone, "Invalid/Timezone")