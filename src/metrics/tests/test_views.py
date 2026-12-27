"""Tests for metrics privacy and public-persona leaderboard endpoints."""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from metrics.models import PersonaMetrics
from metrics.services import LeaderboardPayload, clear_persona_leaderboard_cache
from personas.models import Persona

User = get_user_model()


class PersonaLeaderboardViewTests(TestCase):
    """Ensure leaderboards include only deliberately public personas."""

    def setUp(self):
        clear_persona_leaderboard_cache()
        self.client = Client()
        self.user = User.objects.create_user(
            username="viewer",
            email="viewer@example.com",
            password="password123",
        )
        self.persona = Persona.objects.create(
            user=self.user,
            name="Archivist",
            description="Collects knowledge.",
            public=True,
        )
        PersonaMetrics.objects.create(
            persona=self.persona,
            total_points=880,
            average_rating=4.8,
            total_upvotes=42,
            total_downvotes=3,
            social_count=9,
            achievement_points=240,
        )
        self.private_persona = Persona.objects.create(
            user=self.user,
            name="Private Analyst",
            description="Private metrics must not appear.",
            public=False,
        )
        PersonaMetrics.objects.create(
            persona=self.private_persona,
            total_points=9999,
            average_rating=5.0,
            total_upvotes=999,
        )

    def tearDown(self):
        clear_persona_leaderboard_cache()

    def test_leaderboard_page_renders_for_authenticated_user(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("metrics:leaderboard"))

        self.assertEqual(response.status_code, 200)
        entries = response.context["leaderboard"]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].persona_id, self.persona.id)

    def test_private_persona_is_excluded_from_leaderboard(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("metrics:leaderboard"))

        persona_ids = {entry.persona_id for entry in response.context["leaderboard"]}
        self.assertIn(self.persona.id, persona_ids)
        self.assertNotIn(self.private_persona.id, persona_ids)

    def test_leaderboard_page_invalid_limit_falls_back_to_default(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("metrics:leaderboard"), {"limit": 0})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["leaderboard_limit"], 5)

    def test_leaderboard_api_returns_payload(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("metrics:leaderboard_api"), {"limit": 3})

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual([entry["persona_id"] for entry in payload["results"]], [self.persona.id])
        self.assertIn("generated_at", payload)

    def test_leaderboard_api_rejects_invalid_limit(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("metrics:leaderboard_api"), {"limit": 0})

        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.json())


class PersonaLeaderboardEmptyStateTests(TestCase):
    """Validate API responses when no public personas have recorded metrics."""

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username="observer",
            email="observer@example.com",
            password="password123",
        )

    def test_leaderboard_api_returns_empty_message_when_no_results(self):
        self.client.force_login(self.user)
        empty_payload = LeaderboardPayload(generated_at=timezone.now(), entries=tuple())
        with patch("metrics.views.compute_persona_leaderboard", return_value=empty_payload):
            response = self.client.get(reverse("metrics:leaderboard_api"))

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["results"], [])
        self.assertIn("message", payload)


class PersonaMetricsPrivacyTests(TestCase):
    """Prevent metrics access or enumeration across account boundaries."""

    def setUp(self):
        self.owner = User.objects.create_user(
            username="metricsowner", email="metrics-owner@example.com", password="password123"
        )
        self.other_user = User.objects.create_user(
            username="metricsother", email="metrics-other@example.com", password="password123"
        )
        self.owner_persona = Persona.objects.create(
            user=self.owner, name="Owner Persona", description="Owner only", public=False
        )
        self.other_persona = Persona.objects.create(
            user=self.other_user, name="Other Persona", description="Other only", public=False
        )
        self.owner_metrics = PersonaMetrics.objects.create(
            persona=self.owner_persona, total_points=10
        )
        self.other_metrics = PersonaMetrics.objects.create(
            persona=self.other_persona, total_points=20
        )
        self.client.force_login(self.owner)

    def test_owner_can_read_persona_metrics_json(self):
        response = self.client.get(
            reverse("metrics:persona_metrics", args=[self.owner_persona.id])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["persona"], self.owner_persona.name)

    def test_other_users_metrics_json_returns_404(self):
        response = self.client.get(
            reverse("metrics:persona_metrics", args=[self.other_persona.id])
        )

        self.assertEqual(response.status_code, 404)

    def test_metrics_json_requires_authentication(self):
        self.client.logout()
        response = self.client.get(
            reverse("metrics:persona_metrics", args=[self.owner_persona.id])
        )

        self.assertEqual(response.status_code, 302)

    def test_other_users_metrics_detail_returns_404(self):
        response = self.client.get(
            reverse("metrics:persona_metrics_detail", args=[self.other_persona.id])
        )

        self.assertEqual(response.status_code, 404)

    def test_metrics_get_does_not_create_missing_record(self):
        persona_without_metrics = Persona.objects.create(
            user=self.owner, name="No Metrics", description="No implicit write", public=False
        )

        response = self.client.get(
            reverse("metrics:persona_metrics", args=[persona_without_metrics.id])
        )

        self.assertEqual(response.status_code, 404)
        self.assertFalse(PersonaMetrics.objects.filter(persona=persona_without_metrics).exists())

    def test_analytics_dashboard_contains_only_owned_metrics(self):
        response = self.client.get(reverse("metrics:analytics_dashboard"))

        self.assertEqual(response.status_code, 200)
        metrics = list(response.context["metrics"])
        self.assertEqual(metrics, [self.owner_metrics])
        self.assertNotIn(self.other_metrics, metrics)
