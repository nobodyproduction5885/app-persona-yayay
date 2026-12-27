"""Integration tests for persona views using Django's test client."""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from personas.models import Persona

User = get_user_model()


@override_settings(DEBUG=False)
class PersonaViewTests(TestCase):
    def setUp(self) -> None:
        self.user = User.objects.create_user(
            username="testuser", email="test@example.com", password="password"
        )
        self.other_user = User.objects.create_user(
            username="otheruser", email="other@example.com", password="password"
        )
        self.client.login(username="testuser", password="password")
        self.persona = Persona.objects.create(
            user=self.user,
            name="Test Persona",
            description="Test Description",
            public=True,
            pronouns="They/Them",
            timezone="Europe/London",
        )
        self.private_persona = Persona.objects.create(
            user=self.user,
            name="Private Persona",
            description="Private Description",
            public=False,
            timezone="UTC",
        )

    def test_personas_list_view(self) -> None:
        response = self.client.get(reverse("personas:personas_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test Persona")
        self.assertContains(response, "They/Them")
        self.assertContains(response, "Europe/London")

    def test_persona_detail_view(self) -> None:
        response = self.client.get(reverse("personas:persona_detail", args=[self.persona.id]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test Persona")
        self.assertContains(response, "They/Them")
        self.assertContains(response, "Europe/London")
        self.assertContains(response, reverse("personas:update_persona", args=[self.persona.id]))

    def test_public_persona_detail_is_visible_anonymously_without_owner_controls(self) -> None:
        self.client.logout()
        response = self.client.get(reverse("personas:persona_detail", args=[self.persona.id]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test Persona")
        self.assertNotContains(
            response, reverse("personas:update_persona", args=[self.persona.id])
        )
        self.assertNotContains(
            response, reverse("personas:delete_persona", args=[self.persona.id])
        )

    def test_private_persona_detail_is_hidden_from_anonymous_users(self) -> None:
        self.client.logout()
        response = self.client.get(reverse("personas:persona_detail", args=[self.private_persona.id]))

        self.assertEqual(response.status_code, 404)

    def test_private_persona_detail_is_hidden_from_other_users(self) -> None:
        self.client.logout()
        self.client.login(username="otheruser", password="password")
        response = self.client.get(reverse("personas:persona_detail", args=[self.private_persona.id]))

        self.assertEqual(response.status_code, 404)

    def test_private_persona_detail_is_visible_to_owner(self) -> None:
        response = self.client.get(
            reverse("personas:persona_detail", args=[self.private_persona.id])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Private Persona")
        self.assertContains(
            response, reverse("personas:update_persona", args=[self.private_persona.id])
        )

    def test_personas_list_view_invalid_page_defaults_to_first(self) -> None:
        response = self.client.get(reverse("personas:personas_list"), {"page": "invalid"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test Persona")

    def test_personas_list_view_paginates_results(self) -> None:
        for index in range(1, 7):
            Persona.objects.create(
                user=self.user,
                name=f"Extra Persona {index}",
                description="Extra Description",
                public=True,
            )

        response = self.client.get(reverse("personas:personas_list"), {"page": 2})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test Persona")
        self.assertContains(response, "Extra Persona 1")
        self.assertNotContains(response, "Extra Persona 6")
        page_obj = response.context["page_obj"]
        self.assertEqual(page_obj.number, 2)
        self.assertTrue(page_obj.has_previous)
        self.assertFalse(page_obj.has_next)

    def test_create_persona_view(self) -> None:
        response = self.client.post(
            reverse("personas:create_persona"),
            {
                "name": "New Persona",
                "description": "New Description",
                "public": "on",
                "pronouns": "She/Her",
                "timezone": "America/New_York",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Persona.objects.filter(name="New Persona").exists())
        created = Persona.objects.get(name="New Persona")
        self.assertEqual(created.pronouns, "She/Her")
        self.assertEqual(created.timezone, "America/New_York")

    def test_create_persona_defaults_to_private(self) -> None:
        response = self.client.post(
            reverse("personas:create_persona"),
            {
                "name": "Private By Default",
                "description": "New Description",
                "timezone": "UTC",
            },
        )

        self.assertEqual(response.status_code, 302)
        created = Persona.objects.get(name="Private By Default")
        self.assertFalse(created.public)

    def test_update_persona_view(self) -> None:
        response = self.client.post(
            reverse("personas:update_persona", args=[self.persona.id]),
            {
                "name": "Updated Persona",
                "description": "Updated Description",
                "pronouns": "He/Him",
                "timezone": "Europe/Paris",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.persona.refresh_from_db()
        self.assertEqual(self.persona.name, "Updated Persona")
        self.assertFalse(self.persona.public)
        self.assertEqual(self.persona.pronouns, "He/Him")
        self.assertEqual(self.persona.timezone, "Europe/Paris")

    def test_delete_persona_view(self) -> None:
        response = self.client.post(reverse("personas:delete_persona", args=[self.persona.id]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Persona.objects.filter(id=self.persona.id).exists())

    def test_persona_name_uniqueness_error_message(self) -> None:
        response = self.client.post(
            reverse("personas:create_persona"),
            {
                "name": "Test Persona",
                "description": "Duplicate Description",
                "public": "on",
                "timezone": "Europe/London",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "You already have a persona with this name.")
        self.assertEqual(Persona.objects.filter(name="Test Persona").count(), 1)
