"""Tests for the generate_leaderboard_report management command."""

import json
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from metrics.models import PersonaMetrics
from metrics.services import LeaderboardPayload
from personas.models import Persona

User = get_user_model()


class GenerateLeaderboardReportCommandTests(TestCase):
    """Validate command output and optional JSON serialization."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="runner",
            email="runner@example.com",
            password="password123",
        )
        self.persona = Persona.objects.create(
            user=self.user,
            name="Strategist",
            description="Plans success.",
            public=True,
        )
        PersonaMetrics.objects.create(
            persona=self.persona,
            total_points=512,
            average_rating=4.2,
            total_upvotes=12,
            total_downvotes=2,
            social_count=5,
            achievement_points=140,
        )

    def test_command_prints_table_output(self):
        output = StringIO()
        call_command("generate_leaderboard_report", stdout=output)

        contents = output.getvalue()
        self.assertIn("Persona Leaderboard", contents)
        self.assertIn("runner", contents)

    def test_command_writes_json_payload(self):
        with TemporaryDirectory() as tmpdir:
            json_path = Path(tmpdir) / "leaderboard.json"
            output = StringIO()
            call_command(
                "generate_leaderboard_report",
                "--json",
                str(json_path),
                stdout=output,
            )

            data = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertIn("results", data)
            self.assertIn("persona_name", data["results"][0])


class GenerateLeaderboardReportEmptyTests(TestCase):
    """Ensure the command degrades gracefully when no metrics exist."""

    def test_command_warns_when_no_entries_available(self):
        output = StringIO()
        empty_payload = LeaderboardPayload(generated_at=timezone.now(), entries=tuple())

        with patch(
            "metrics.management.commands.generate_leaderboard_report.compute_persona_leaderboard",
            return_value=empty_payload,
        ):
            call_command("generate_leaderboard_report", stdout=output)

        contents = output.getvalue()
        self.assertIn("No leaderboard entries available.", contents)
