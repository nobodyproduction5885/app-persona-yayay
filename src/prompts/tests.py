from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from social.models import Category

from .models import Prompt
from .views import PromptListView

User = get_user_model()


@override_settings(
    TEMPLATES=[
        {
            "BACKEND": "django.template.backends.django.DjangoTemplates",
            "DIRS": [Path(__file__).resolve().parent.parent / "templates"],
            "APP_DIRS": True,
            "OPTIONS": {
                "context_processors": [
                    "django.template.context_processors.debug",
                    "django.template.context_processors.request",
                    "django.contrib.auth.context_processors.auth",
                    "django.contrib.messages.context_processors.messages",
                ],
            },
        }
    ]
)
class PromptTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser4", email="test4@example.com", password="testpass123"
        )
        self.other_user = User.objects.create_user(
            username="promptother", email="prompt-other@example.com", password="testpass123"
        )
        self.category = Category.objects.create(name="Test Category")
        self.prompt = Prompt.objects.create(
            text="Initial Prompt",
            author=self.user,
            rating=3,
            category=self.category,
            engagement_type="discussion",
            is_public=True,
        )
        self.owner_private_prompt = Prompt.objects.create(
            text="Owner Private Prompt",
            author=self.user,
            rating=3,
            category=self.category,
            engagement_type="discussion",
            is_public=False,
        )
        self.other_private_prompt = Prompt.objects.create(
            text="Other Private Prompt",
            author=self.other_user,
            rating=3,
            category=self.category,
            engagement_type="discussion",
            is_public=False,
        )
        self.factory = RequestFactory()

    def _list_queryset_for(self, user):
        request = self.factory.get(reverse("prompts:prompt_list"))
        request.user = user
        view = PromptListView()
        view.request = request
        return set(view.get_queryset())

    def test_anonymous_list_queryset_contains_only_public_prompts(self):
        prompts = self._list_queryset_for(AnonymousUser())
        self.assertEqual(prompts, {self.prompt})

    def test_authenticated_list_queryset_contains_public_and_owned_prompts(self):
        prompts = self._list_queryset_for(self.user)
        self.assertIn(self.prompt, prompts)
        self.assertIn(self.owner_private_prompt, prompts)
        self.assertNotIn(self.other_private_prompt, prompts)

    def test_anonymous_prompt_list_renders_only_public_prompt(self):
        response = self.client.get(reverse("prompts:prompt_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Initial Prompt")
        self.assertNotContains(response, "Owner Private Prompt")
        self.assertNotContains(response, "Other Private Prompt")

    def test_owner_prompt_list_renders_public_and_owned_private_prompt(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("prompts:prompt_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Initial Prompt")
        self.assertContains(response, "Owner Private Prompt")
        self.assertNotContains(response, "Other Private Prompt")

    def test_public_prompt_detail_renders_anonymously(self):
        response = self.client.get(reverse("prompts:prompt_detail", args=[self.prompt.id]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Initial Prompt")

    def test_other_users_private_prompt_detail_returns_404(self):
        self.client.force_login(self.user)
        response = self.client.get(
            reverse("prompts:prompt_detail", args=[self.other_private_prompt.id])
        )
        self.assertEqual(response.status_code, 404)

    def test_prompt_create_view_defaults_to_private(self):
        self.client.login(username="testuser4", password="testpass123")
        response = self.client.post(
            reverse("prompts:prompt_create"),
            {
                "text": "New Prompt Description",
                "category": self.category.id,
                "rating": 5,
                "engagement_type": "discussion",
            },
        )

        self.assertEqual(response.status_code, 302)
        created = Prompt.objects.get(text="New Prompt Description")
        self.assertEqual(created.author, self.user)
        self.assertFalse(created.is_public)

    def test_prompt_can_be_explicitly_created_public(self):
        self.client.login(username="testuser4", password="testpass123")
        response = self.client.post(
            reverse("prompts:prompt_create"),
            {
                "text": "Explicit Public Prompt",
                "category": self.category.id,
                "rating": 5,
                "engagement_type": "discussion",
                "is_public": "on",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(Prompt.objects.get(text="Explicit Public Prompt").is_public)

    def test_prompt_update_view(self):
        self.client.login(username="testuser4", password="testpass123")
        response = self.client.post(
            reverse("prompts:prompt_update", args=[self.prompt.id]),
            {
                "text": "Updated Prompt Description",
                "category": self.category.id,
                "rating": 5,
                "engagement_type": "discussion",
                "is_public": "on",
            },
        )

        self.assertEqual(response.status_code, 302)
        updated = Prompt.objects.get(id=self.prompt.id)
        self.assertEqual(updated.text, "Updated Prompt Description")
        self.assertTrue(updated.is_public)

    def test_other_user_cannot_update_prompt(self):
        self.client.force_login(self.other_user)
        response = self.client.post(
            reverse("prompts:prompt_update", args=[self.prompt.id]),
            {
                "text": "Unauthorized Prompt Update",
                "category": self.category.id,
                "rating": 5,
                "engagement_type": "discussion",
            },
        )

        self.assertEqual(response.status_code, 404)
        self.prompt.refresh_from_db()
        self.assertEqual(self.prompt.text, "Initial Prompt")

    def test_prompt_delete_view(self):
        self.client.login(username="testuser4", password="testpass123")
        response = self.client.post(reverse("prompts:prompt_delete", args=[self.prompt.id]))

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Prompt.objects.filter(id=self.prompt.id).exists())

    def test_other_user_cannot_delete_prompt(self):
        self.client.force_login(self.other_user)
        response = self.client.post(reverse("prompts:prompt_delete", args=[self.prompt.id]))

        self.assertEqual(response.status_code, 404)
        self.assertTrue(Prompt.objects.filter(id=self.prompt.id).exists())
