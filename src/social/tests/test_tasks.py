"""Unit tests for the social Celery tasks."""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings

from social.models import Follow, Notification, Post, Tag
from social.tasks import cache_post, notify_users

User = get_user_model()


class CachePostTaskTests(TestCase):
    """Validate the behaviour of the ``cache_post`` task."""

    def setUp(self) -> None:
        cache.clear()
        self.author = User.objects.create_user(
            username="author",
            email="author@example.com",
            password="pass",
        )
        self.post = Post.objects.create(
            title="Cached post",
            content="content",
            author=self.author,
        )
        self.cache_key = f"social:post:{self.post.pk}"

    def test_cache_post_serializes_post_payload(self) -> None:
        """The task stores a serialized payload in the configured cache."""

        tag = Tag.objects.create(name="updates")
        self.post.tags.add(tag)

        result = cache_post.apply(args=[self.post.pk]).get()

        self.assertEqual(result, 1)
        payload = cache.get(self.cache_key)
        self.assertIsNotNone(payload)
        self.assertEqual(payload["id"], self.post.pk)
        self.assertEqual(payload["title"], self.post.title)
        self.assertEqual(payload["tag_ids"], [tag.pk])

    @override_settings(SOCIAL_POST_CACHE_TIMEOUT=5)
    def test_cache_post_respects_override_timeout(self) -> None:
        """The cache timeout can be overridden via Django settings."""

        cache_post.apply(args=[self.post.pk]).get()

        payload = cache.get(self.cache_key)
        self.assertIsNotNone(payload)

    def test_cache_post_missing_post_returns_zero(self) -> None:
        """A missing post is handled gracefully."""

        result = cache_post.apply(args=[9999]).get()
        self.assertEqual(result, 0)


class NotifyUsersTaskTests(TestCase):
    """Coverage for the ``notify_users`` task."""

    def setUp(self) -> None:
        cache.clear()
        self.author = User.objects.create_user(
            username="author",
            email="author@example.com",
            password="pass",
        )
        self.follower = User.objects.create_user(
            username="follower",
            email="follower@example.com",
            password="pass",
        )

    def test_notify_users_returns_zero_without_followers(self) -> None:
        post = Post.objects.create(title="No followers", content="content", author=self.author)

        result = notify_users.apply(args=[post.pk]).get()

        self.assertEqual(result, 0)
        self.assertEqual(Notification.objects.count(), 0)

    def test_notify_users_creates_notifications(self) -> None:
        post = Post.objects.create(title="Followers", content="content", author=self.author)
        Follow.objects.create(follower=self.follower, followed=self.author)

        result = notify_users.apply(args=[post.pk]).get()

        self.assertEqual(result, 1)
        notification = Notification.objects.get(user=self.follower)
        self.assertIn(post.title, notification.message)
