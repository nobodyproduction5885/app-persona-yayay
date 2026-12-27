from decimal import Decimal
from datetime import UTC, datetime

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from personas.models import Persona

from . import custom_tags
from .models import Category, Notification, Post, Tag

User = get_user_model()


class ClassificationTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser(
            username="testuser", email="test@example.com", password="testpass123"
        )
        self.client.login(username="testuser", password="testpass123")
        self.category = Category.objects.create(name="TestCategory")
        self.tag = Tag.objects.create(name="TestTag")

    def test_create_tag(self):
        response = self.client.post(reverse("social:tag_create"), {"name": "NewTag"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Tag.objects.filter(name="NewTag").exists())

    def test_create_category(self):
        response = self.client.post(reverse("social:category_create"), {"name": "NewCategory"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Category.objects.filter(name="NewCategory").exists())


class PostTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser2", email="test2@example.com", password="testpass123"
        )
        self.persona = Persona.objects.create(user=self.user, name="TestPersona")
        self.post = Post.objects.create(
            author=self.user, title="Test Post", content="Test Content", persona=self.persona
        )

    def test_post_detail_view(self):
        self.client.login(username="testuser2", password="testpass123")
        response = self.client.get(reverse("social:post_detail", args=[self.post.id]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.post.content)

    def test_post_list_view(self):
        self.client.login(username="testuser2", password="testpass123")
        response = self.client.get(reverse("social:list_posts"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.post.title)


class NotificationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser3", email="test3@example.com", password="testpass123"
        )
        self.notification = Notification.objects.create(user=self.user, message="Test notification")

    def test_notification_creation(self):
        self.assertEqual(self.notification.message, "Test notification")
        self.assertFalse(self.notification.is_read)

    def test_notification_list_view(self):
        self.client.login(username="testuser3", password="testpass123")
        response = self.client.get(reverse("social:list_notifications"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test notification")


class CustomTagsTests(SimpleTestCase):
    def test_summarize_data_supports_generators(self):
        # Generators do not expose ``len`` and previously triggered ``TypeError``.
        summary = custom_tags.summarize_data({"value": number} for number in range(5))
        self.assertEqual(summary, {"count": 5, "max_value": 4})

    def test_summarize_data_handles_missing_values(self):
        data = [{"value": 3}, {"other": 1}, {"value": 1}]
        self.assertEqual(
            custom_tags.summarize_data(data),
            {"count": 3, "max_value": 3},
        )

    def test_summarize_data_with_none(self):
        self.assertEqual(custom_tags.summarize_data(None), {"count": 0, "max_value": None})

    def test_summarize_data_with_plain_numbers(self):
        self.assertEqual(
            custom_tags.summarize_data([1, 10, 3]),
            {"count": 3, "max_value": 10},
        )

    def test_summarize_data_skips_incomparable_values(self):
        self.assertEqual(
            custom_tags.summarize_data([{"value": 3}, {"value": "not comparable"}, {"value": 12}]),
            {"count": 3, "max_value": 12},
        )

    def test_summarize_data_treats_mapping_input_as_single_item(self):
        self.assertEqual(
            custom_tags.summarize_data({"value": 9}),
            {"count": 1, "max_value": 9},
        )

    def test_summarize_data_handles_mapping_of_items(self):
        self.assertEqual(
            custom_tags.summarize_data(
                {
                    "first": {"value": 2},
                    "second": {"value": 5},
                    "third": {"value": 1},
                }
            ),
            {"count": 3, "max_value": 5},
        )

    def test_summarize_data_skips_none_values(self):
        self.assertEqual(
            custom_tags.summarize_data([{"value": None}, {"value": 7}]),
            {"count": 2, "max_value": 7},
        )

    def test_summarize_data_skips_nan_values(self):
        self.assertEqual(
            custom_tags.summarize_data([{"value": float("nan")}, {"value": 3.2}]),
            {"count": 2, "max_value": 3.2},
        )

    def test_summarize_data_supports_decimal_values(self):
        self.assertEqual(
            custom_tags.summarize_data([{"value": Decimal("1.1")}, {"value": Decimal("2.4")}]),
            {"count": 2, "max_value": Decimal("2.4")},
        )

    def test_summarize_data_skips_unorderable_values(self):
        self.assertEqual(
            custom_tags.summarize_data([{"value": ["a"]}, {"value": 5}]),
            {"count": 2, "max_value": 5},
        )

    def test_summarize_data_supports_datetime_values(self):
        earlier = datetime(2024, 1, 1, tzinfo=UTC)
        later = datetime(2024, 6, 1, tzinfo=UTC)
        self.assertEqual(
            custom_tags.summarize_data([{"value": earlier}, {"value": later}]),
            {"count": 2, "max_value": later},
        )

    def test_summarize_data_treats_strings_as_single_items(self):
        self.assertEqual(
            custom_tags.summarize_data("status"),
            {"count": 1, "max_value": "status"},
        )

    def test_summarize_data_ignores_value_attribute_failures(self):
        class BrokenValue:
            @property
            def value(self):
                raise RuntimeError("unavailable")

        data = [BrokenValue(), {"value": 7}]
        self.assertEqual(
            custom_tags.summarize_data(data),
            {"count": 2, "max_value": 7},
        )

    def test_summarize_data_skips_values_raising_during_comparison(self):
        class NoisyComparable:
            def __lt__(self, other):
                raise ValueError("cannot order")

            def __gt__(self, other):
                raise ValueError("cannot order")

        self.assertEqual(
            custom_tags.summarize_data([{"value": 5}, {"value": NoisyComparable()}]),
            {"count": 2, "max_value": 5},
        )
