"""Views for the home dashboard, static pages, and feed utilities."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import Any

from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import QuerySet
from django.http import HttpRequest, JsonResponse
from django.views.generic import ListView, TemplateView

from metrics.services import compute_persona_leaderboard

from .models import ChatFeed, HomePageContent, ImageFeed, PersonaFeed, PromptsFeed

logger = logging.getLogger(__name__)

_FEED_MODELS = {
    "chat": ChatFeed,
    "image": ImageFeed,
    "prompts": PromptsFeed,
    "persona": PersonaFeed,
}


def _owned_feed_queryset(model: Any, user: Any) -> QuerySet[Any]:
    """Return feed records owned by ``user`` with safe relation loading."""

    queryset = model.objects.filter(user=user).select_related("user")
    if model is not PromptsFeed:
        queryset = queryset.select_related("persona")
    return queryset.order_by("-created_at")


def _owned_feed_items(user: Any) -> list[Any]:
    """Merge all owner-scoped feed types in reverse chronological order."""

    items: list[Any] = []
    for model in _FEED_MODELS.values():
        items.extend(_owned_feed_queryset(model, user))
    return sorted(items, key=lambda item: item.created_at, reverse=True)


class HomeView(LoginRequiredMixin, TemplateView):
    """Render the main dashboard for authenticated users."""

    template_name = "home/home.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Include the latest published homepage content and account-owned feed."""

        context = super().get_context_data(**kwargs)
        content = HomePageContent.objects.filter(status="published").order_by("-created_at").first()
        if not content:
            logger.warning("No published homepage content found.")

        leaderboard_payload = self._load_leaderboard()
        context.update(
            {
                "content": content,
                "mode": "home",
                "feed_items": self.get_feed_items(),
                "persona_leaderboard": leaderboard_payload["entries"],
                "leaderboard_generated_at": leaderboard_payload["generated_at"],
            }
        )
        return context

    def get_feed_items(self) -> QuerySet[PersonaFeed]:
        """Return recent persona feed items owned by the current user."""

        return (
            PersonaFeed.objects.filter(user=self.request.user)
            .select_related("persona")
            .order_by("-created_at")[:10]
        )

    def _load_leaderboard(self) -> dict[str, object]:
        """Retrieve public-persona leaderboard data with a safe default limit."""

        raw_limit = self.request.GET.get("leaderboard_limit", 5)
        try:
            limit = int(raw_limit)
            payload = compute_persona_leaderboard(limit=limit)
        except (ValueError, TypeError):
            logger.warning(
                "Invalid leaderboard limit on dashboard; defaulting to five entries.",
                extra={"limit": raw_limit},
            )
            payload = compute_persona_leaderboard()
        return {"entries": payload.entries, "generated_at": payload.generated_at}


class IndexView(LoginRequiredMixin, TemplateView):
    template_name = "home/index.html"


class LandingPageView(TemplateView):
    template_name = "pages/landing_page.html"


class AboutView(TemplateView):
    template_name = "pages/about.html"


class BlogView(TemplateView):
    template_name = "pages/blog.html"


class ContactView(TemplateView):
    template_name = "pages/contact.html"


class FAQView(TemplateView):
    template_name = "pages/faq.html"


class PricingView(TemplateView):
    template_name = "pages/pricing.html"


class PrivacyView(TemplateView):
    template_name = "pages/privacy.html"


class SupportView(TemplateView):
    template_name = "pages/support.html"


class TermsView(TemplateView):
    template_name = "pages/terms.html"


class PaginatedListView(ListView):
    """Base view with bounded per-page pagination via query parameters."""

    paginate_by = 10

    def get_paginate_by(self, queryset: Any) -> int:
        raw_per_page = self.request.GET.get("per_page", self.paginate_by)
        try:
            per_page = int(raw_per_page)
        except (TypeError, ValueError):
            logger.warning("Invalid per_page parameter.", extra={"per_page": raw_per_page})
            return int(self.paginate_by)
        return max(1, min(per_page, 100))


class FeedListView(LoginRequiredMixin, PaginatedListView):
    """Render account-owned legacy feed entries."""

    template_name = "home/all_feed.html"

    def get_queryset(self) -> Iterable[Any]:
        feed_type = self.request.GET.get("type", "all")
        if feed_type == "all":
            return _owned_feed_items(self.request.user)
        model = _FEED_MODELS.get(feed_type, PersonaFeed)
        self.model = model
        return _owned_feed_queryset(model, self.request.user)

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context.update({"feed_type": self.request.GET.get("type", "all"), "mode": "list_feed"})
        return context


class FilterFeedsView(LoginRequiredMixin, TemplateView):
    """Return account-owned legacy feed summaries as JSON."""

    template_name = "home/filter_feeds.html"

    def get(self, request: HttpRequest, *args: Any, **kwargs: Any) -> JsonResponse:
        feed_type = request.GET.get("type", "all")
        page = request.GET.get("page", 1)
        raw_limit = request.GET.get("limit", 10)

        try:
            items_per_page = int(raw_limit)
            if not 1 <= items_per_page <= 100:
                raise ValidationError("limit must be between 1 and 100")

            if feed_type == "all":
                queryset: Iterable[Any] = _owned_feed_items(request.user)
            else:
                model = _FEED_MODELS.get(feed_type, PersonaFeed)
                queryset = _owned_feed_queryset(model, request.user)

            paginator = Paginator(queryset, items_per_page)
            page_obj = paginator.get_page(page)
            data = {
                "feeds": [
                    {
                        "title": item.title,
                        "id": item.id,
                        "user": item.user.username,
                        "created_at": item.created_at.strftime("%Y-%m-%d %H:%M:%S"),
                        "url": item.get_absolute_url(),
                    }
                    for item in page_obj.object_list
                ],
                "has_next": page_obj.has_next(),
                "next_page_number": page_obj.next_page_number() if page_obj.has_next() else None,
                "has_previous": page_obj.has_previous(),
                "previous_page_number": (
                    page_obj.previous_page_number() if page_obj.has_previous() else None
                ),
            }
            return JsonResponse(data)
        except (TypeError, ValueError, ValidationError) as exc:
            return JsonResponse({"error": str(exc)}, status=400)
        except Exception:
            logger.exception("Error filtering feeds")
            return JsonResponse({"error": "Unexpected error occurred."}, status=500)
