"""Celery tasks for the social application."""

from __future__ import annotations

from typing import Any

from celery import shared_task
from celery.exceptions import MaxRetriesExceededError
from celery.utils.log import get_task_logger
from django.conf import settings
from django.core.cache import cache
from django.db import transaction

from .models import Notification, Post

logger = get_task_logger(__name__)

_CACHE_KEY_TEMPLATE = "social:post:{post_id}"
_CACHE_TIMEOUT_SECONDS = 15 * 60


def _post_cache_timeout() -> int:
    """Return the cache timeout for serialized posts."""

    return getattr(settings, "SOCIAL_POST_CACHE_TIMEOUT", _CACHE_TIMEOUT_SECONDS)


def _serialize_post(post: Post) -> dict[str, Any]:
    """Convert a post to a JSON-serializable payload for caching."""

    return {
        "id": post.pk,
        "title": post.title,
        "content": post.content,
        "author_id": post.author_id,
        "persona_id": post.persona_id,
        "tag_ids": list(post.tags.values_list("id", flat=True)),
        "created_at": post.created_at.isoformat(),
        "updated_at": post.updated_at.isoformat(),
        "is_active": post.is_active,
    }


@shared_task(
    bind=True,
    default_retry_delay=60,
    max_retries=3,
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
)
def cache_post(self, post_id: int) -> int:
    """Cache a serialized representation of the given post."""

    try:
        post = (
            Post.objects.select_related("author", "persona")
            .prefetch_related("tags")
            .get(pk=post_id)
        )
    except Post.DoesNotExist:
        logger.warning("cache_post task: Post id %s does not exist", post_id)
        return 0
    except Exception as exc:  # pragma: no cover - defensive retry path
        logger.exception("cache_post task failed for Post id %s", post_id)
        try:
            raise self.retry(exc=exc)
        except MaxRetriesExceededError:
            logger.error("cache_post task exceeded max retries for Post id %s", post_id)
            raise

    cache_key = _CACHE_KEY_TEMPLATE.format(post_id=post_id)
    payload = _serialize_post(post)
    cache.set(cache_key, payload, timeout=_post_cache_timeout())
    logger.debug("cache_post task cached Post id %s", post_id)
    return 1


@shared_task(
    bind=True,
    default_retry_delay=60,
    max_retries=3,
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
)
def notify_users(self, post_id: int) -> int:
    """Create notifications for followers of a post author."""

    try:
        post = (
            Post.objects.select_related("author")
            .prefetch_related("author__followers__follower")
            .get(pk=post_id)
        )
    except Post.DoesNotExist:
        logger.warning("notify_users task: Post id %s does not exist", post_id)
        return 0
    except Exception as exc:  # pragma: no cover - defensive retry path
        logger.exception("notify_users task failed retrieving Post id %s", post_id)
        try:
            raise self.retry(exc=exc)
        except MaxRetriesExceededError:
            logger.error("notify_users task exceeded max retries fetching Post id %s", post_id)
            raise

    followers = [follow.follower for follow in post.author.followers.all()]
    if not followers:
        logger.info("notify_users task: no followers to notify for Post id %s", post_id)
        return 0

    notifications = [
        Notification(
            user=follower,
            message=f"New post by {post.author.username}: {post.title}",
        )
        for follower in followers
    ]

    try:
        with transaction.atomic():
            created = Notification.objects.bulk_create(notifications, batch_size=500)
    except Exception as exc:  # pragma: no cover - defensive retry path
        logger.exception("notify_users bulk_create failed for Post id %s", post_id)
        try:
            raise self.retry(exc=exc)
        except MaxRetriesExceededError:
            logger.error(
                "notify_users task exceeded max retries during bulk_create for Post id %s",
                post_id,
            )
            raise

    logger.info("notify_users task created %s notifications for Post id %s", len(created), post_id)
    return len(created)
