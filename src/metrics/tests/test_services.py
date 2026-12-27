"""Tests for the persona leaderboard service helpers."""

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings

from metrics.models import PersonaMetrics
from metrics.services import (
    clear_persona_leaderboard_cache,
    compute_persona_leaderboard,
    warm_persona_leaderboard_cache,
)
from personas.models import Persona

User = get_user_model()


@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "metrics-test",
        }
    }
)
class ComputePersonaLeaderboardTests(TestCase):
    """Exercise ordering, limits, and caching behaviour for the leaderboard."""

    def setUp(self):
        super().setUp()
        cache.clear()

        self.owner = User.objects.create_user(
            username="owner",
            email="owner@example.com",
            password="password123",
        )
        self.other_owner = User.objects.create_user(
            username="challenger",
            email="challenger@example.com",
            password="password123",
        )

        self.persona_a = Persona.objects.create(
            user=self.owner,
            name="Archivist",
            description="Collects knowledge.",
            public=True,
        )
        self.persona_b = Persona.objects.create(
            user=self.other_owner,
            name="Navigator",
            description="Guides explorers.",
            public=True,
        )

        self.metrics_a = PersonaMetrics.objects.create(
            persona=self.persona_a,
            total_points=750,
            achievement_points=320,
            average_rating=4.5,
            social_count=12,
            total_upvotes=18,
            total_downvotes=1,
        )
        self.metrics_b = PersonaMetrics.objects.create(
            persona=self.persona_b,
            total_points=420,
            achievement_points=120,
            average_rating=4.9,
            social_count=4,
            total_upvotes=9,
            total_downvotes=0,
        )

    def test_leaderboard_orders_by_total_points_and_rating(self):
        payload = compute_persona_leaderboard(limit=5)

        self.assertEqual(len(payload.entries), 2)
        self.assertEqual(payload.entries[0].persona_id, self.persona_a.id)
        self.assertEqual(payload.entries[1].persona_id, self.persona_b.id)

    def test_leaderboard_respects_limit(self):
        payload = compute_persona_leaderboard(limit=1)
        self.assertEqual(len(payload.entries), 1)
        self.assertEqual(payload.entries[0].persona_id, self.persona_a.id)

    def test_leaderboard_cache_returns_same_payload_until_cleared(self):
        compute_persona_leaderboard(limit=5)
        self.metrics_b.total_points = 999
        self.metrics_b.save(update_fields=["total_points"])

        cached_payload = compute_persona_leaderboard(limit=5)
        self.assertEqual(cached_payload.entries[0].persona_id, self.persona_a.id)

        clear_persona_leaderboard_cache(limit=5)
        refreshed_payload = compute_persona_leaderboard(limit=5)
        self.assertEqual(refreshed_payload.entries[0].persona_id, self.persona_b.id)

    def test_invalid_limit_raises_value_error(self):
        with self.assertRaises(ValueError):
            compute_persona_leaderboard(limit=0)
        with self.assertRaises(ValueError):
            compute_persona_leaderboard(limit=1000)

    def test_warm_cache_invokes_leaderboard_computation(self):
        payload = warm_persona_leaderboard_cache(limit=5)

        self.assertEqual(len(payload.entries), 2)
        self.assertEqual(payload.entries[0].persona_name, "Archivist")

    def test_clearing_without_limit_invalidates_all_known_keys(self):
        compute_persona_leaderboard(limit=5)
        cache_key = "metrics:public_persona_leaderboard:v2:5"
        self.assertIsNotNone(cache.get(cache_key))

        clear_persona_leaderboard_cache()

        self.assertIsNone(cache.get(cache_key))
