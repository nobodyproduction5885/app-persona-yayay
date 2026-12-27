from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from personas.models import Persona

from .models import PersonaChat, PersonaImage

User = get_user_model()


class ContentOwnershipTestMixin:
    def create_users_and_personas(self):
        self.user = User.objects.create_user(
            username="contentowner", email="owner@example.com", password="testpass123"
        )
        self.other_user = User.objects.create_user(
            username="contentother", email="other@example.com", password="testpass123"
        )
        self.persona = Persona.objects.create(
            name="Owner Persona", description="Owned", user=self.user
        )
        self.other_persona = Persona.objects.create(
            name="Other Persona", description="Not owned", user=self.other_user
        )
        self.client.login(username="contentowner", password="testpass123")

    def set_active_persona(self, persona):
        session = self.client.session
        session["active_persona_id"] = persona.id
        session.save()


class PersonaSelectionSecurityTests(ContentOwnershipTestMixin, TestCase):
    def setUp(self):
        self.create_users_and_personas()

    def test_persona_picker_lists_only_owned_personas(self):
        response = self.client.get(reverse("content:select_persona"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Owner Persona")
        self.assertNotContains(response, "Other Persona")

    def test_cannot_select_another_users_persona(self):
        response = self.client.post(
            reverse("content:select_persona"), {"persona_id": self.other_persona.id}
        )

        self.assertEqual(response.status_code, 404)
        self.assertNotIn("active_persona_id", self.client.session)


class PersonaChatViewTests(ContentOwnershipTestMixin, TestCase):
    def setUp(self):
        self.create_users_and_personas()
        self.chat = PersonaChat.objects.create(
            persona=self.persona, content="Test Chat", is_public=True
        )
        self.other_chat = PersonaChat.objects.create(
            persona=self.other_persona, content="Other User Chat", is_public=False
        )
        self.set_active_persona(self.persona)

    def test_chat_list_view(self):
        response = self.client.get(reverse("content:chat_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test Chat")
        self.assertNotContains(response, "Other User Chat")

    def test_chat_detail_view(self):
        response = self.client.get(reverse("content:chat_detail", args=[self.chat.id]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.chat.content)

    def test_chat_create_view(self):
        response = self.client.post(
            reverse("content:create_chat"),
            {
                "content": "New Chat",
                "is_public": True,
            },
        )
        self.assertEqual(response.status_code, 302)
        created = PersonaChat.objects.get(content="New Chat")
        self.assertEqual(created.persona, self.persona)

    def test_tampered_session_cannot_read_another_users_chats(self):
        self.set_active_persona(self.other_persona)

        response = self.client.get(reverse("content:chat_list"))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Other User Chat")
        self.assertNotIn("active_persona_id", self.client.session)

    def test_tampered_session_cannot_create_chat_for_another_user(self):
        self.set_active_persona(self.other_persona)

        response = self.client.post(
            reverse("content:create_chat"),
            {"content": "Injected Chat", "is_public": False},
        )

        self.assertRedirects(response, reverse("content:select_persona"))
        self.assertFalse(PersonaChat.objects.filter(content="Injected Chat").exists())

    def test_other_users_chat_detail_returns_404(self):
        self.set_active_persona(self.other_persona)

        response = self.client.get(reverse("content:chat_detail", args=[self.other_chat.id]))

        self.assertEqual(response.status_code, 404)


class PersonaImageViewTests(ContentOwnershipTestMixin, TestCase):
    def setUp(self):
        self.create_users_and_personas()
        self.image = PersonaImage.objects.create(
            persona=self.persona, caption="Test Image", image="path/to/image.jpg", is_public=True
        )
        self.other_image = PersonaImage.objects.create(
            persona=self.other_persona,
            caption="Other User Image",
            image="path/to/other-image.jpg",
            is_public=False,
        )
        self.set_active_persona(self.persona)

    def test_image_list_view(self):
        response = self.client.get(reverse("content:image_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test Image")
        self.assertNotContains(response, "Other User Image")

    def test_image_detail_view(self):
        response = self.client.get(reverse("content:image_detail", args=[self.image.id]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.image.caption)

    def test_image_create_view(self):
        import io

        from PIL import Image

        img = Image.new("RGB", (10, 10), color="red")
        img_buffer = io.BytesIO()
        img.save(img_buffer, format="JPEG")
        img_buffer.seek(0)

        image_content = SimpleUploadedFile(
            "test_image.jpg", img_buffer.getvalue(), content_type="image/jpeg"
        )
        response = self.client.post(
            reverse("content:create_image"),
            {
                "caption": "New Image",
                "is_public": True,
                "image": image_content,
            },
        )
        self.assertEqual(response.status_code, 302)
        created = PersonaImage.objects.get(caption="New Image")
        self.assertEqual(created.persona, self.persona)

    def test_tampered_session_cannot_read_another_users_images(self):
        self.set_active_persona(self.other_persona)

        response = self.client.get(reverse("content:image_list"))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Other User Image")
        self.assertNotIn("active_persona_id", self.client.session)

    def test_other_users_image_detail_returns_404(self):
        self.set_active_persona(self.other_persona)

        response = self.client.get(reverse("content:image_detail", args=[self.other_image.id]))

        self.assertEqual(response.status_code, 404)
