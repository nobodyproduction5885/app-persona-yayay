"""Views for surfacing persona metrics, skill trends, and analytics."""

from __future__ import annotations

import logging
from typing import Any, cast

from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import DetailView, ListView, TemplateView

from leveling.models import Skill

from .models import PersonaMetrics, Rating, Tier, Upvote
from .services import compute_persona_leaderboard

logger = logging.getLogger(__name__)


@login_required
def persona_metrics(request: HttpRequest, persona_id: int) -> JsonResponse:
    """Return metrics only for a persona owned by the authenticated user."""

    metrics = get_object_or_404(
        PersonaMetrics.objects.select_related("persona"),
        persona_id=persona_id,
        persona__user=request.user,
    )
    persona = metrics.persona
    data = {
        "persona": persona.name,
        "metrics": {
            "social_count": metrics.social_count,
            "achievement_points": metrics.achievement_points,
            "total_points": metrics.total_points,
            "total_attempts": metrics.total_attempts,
            "highest_score": metrics.highest_score,
            "last_updated": metrics.last_updated.strftime("%Y-%m-%d %H:%M:%S"),
            "average_rating": metrics.average_rating,
            "total_upvotes": metrics.total_upvotes,
            "total_downvotes": metrics.total_downvotes,
        },
    }
    return JsonResponse(data)


class PersonaMetricsDetailView(LoginRequiredMixin, DetailView):
    """Render metrics only for a persona owned by the authenticated user."""

    model = PersonaMetrics
    template_name = "metrics/metrics.html"
    context_object_name = "metrics"

    def get_object(self, queryset: QuerySet[PersonaMetrics] | None = None) -> PersonaMetrics:
        """Fetch an existing owner-scoped metrics row without mutating state on GET."""

        persona_id = self.kwargs.get("persona_id")
        return get_object_or_404(
            PersonaMetrics.objects.select_related("persona"),
            persona_id=persona_id,
            persona__user=self.request.user,
        )

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Inject persona metadata and view mode toggles for the template."""

        context = super().get_context_data(**kwargs)
        context["persona"] = self.object.persona
        context["mode"] = "detail_metrics"
        return context


class MetricsListView(LoginRequiredMixin, ListView):
    """List all skills that have associated metrics for browsing."""

    model = Skill
    template_name = "metrics/metrics.html"
    context_object_name = "skills"

    def get_queryset(self) -> QuerySet[Skill]:
        """Return skills ordered alphabetically for a predictable UX."""

        queryset = Skill.objects.all().order_by("name")
        return cast(QuerySet[Skill], queryset)

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Flag the template to render the list view mode."""

        context = super().get_context_data(**kwargs)
        context["mode"] = "list_metrics"
        return context


class MetricsDetailView(LoginRequiredMixin, DetailView):
    """Surface tier, upvote, and rating information for a single skill."""

    model = Skill
    template_name = "metrics/metrics.html"
    context_object_name = "skill"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Combine related objects so the template can render a full dashboard."""

        context = super().get_context_data(**kwargs)
        persona_manager = getattr(self.request.user, "personas", None)
        persona = None
        if persona_manager is not None and hasattr(persona_manager, "first"):
            persona = persona_manager.first()
        if persona is None:
            tier_queryset = Tier.objects.none()
            upvote_queryset = Upvote.objects.none()
            rating_queryset = Rating.objects.none()
        else:
            tier_queryset = Tier.objects.filter(persona=persona, skill=self.object)
            upvote_queryset = Upvote.objects.filter(persona=persona, skill=self.object)
            rating_queryset = Rating.objects.filter(persona=persona, skill=self.object)
        context.update(
            {
                "tiers": tier_queryset,
                "upvotes": upvote_queryset,
                "ratings": rating_queryset,
            }
        )
        context["mode"] = "detail_metric"
        return context


@login_required
def analytics_dashboard(request: HttpRequest) -> HttpResponse:
    """Render analytics for personas owned by the authenticated user."""

    metrics = PersonaMetrics.objects.filter(persona__user=request.user).select_related("persona")
    context = {"metrics": metrics, "mode": "analytics_dashboard"}
    return render(request, "metrics/metrics.html", context)


class PersonaLeaderboardView(LoginRequiredMixin, TemplateView):
    """Render the public-persona leaderboard for authenticated users."""

    template_name = "metrics/leaderboard.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Return leaderboard entries, timestamps, and configuration."""

        context = super().get_context_data(**kwargs)
        raw_limit = self.request.GET.get("limit", 5)
        try:
            limit = int(raw_limit)
            payload = compute_persona_leaderboard(limit=limit)
        except (ValueError, TypeError):
            logger.warning(
                "Invalid leaderboard limit provided; falling back to default.", extra={"limit": raw_limit}
            )
            payload = compute_persona_leaderboard()
            limit = 5

        context.update(
            {
                "leaderboard": payload.entries,
                "leaderboard_limit": int(limit),
                "generated_at": payload.generated_at,
                "mode": "leaderboard",
            }
        )
        return context


class PersonaLeaderboardAPIView(LoginRequiredMixin, View):
    """Expose the public-persona leaderboard payload as JSON."""

    http_method_names = ["get"]

    def get(
        self, request: HttpRequest, *args: Any, **kwargs: Any
    ) -> JsonResponse:  # noqa: D401 - Django signature
        """Return the leaderboard in JSON form, honouring the ``limit`` query parameter."""

        raw_limit = request.GET.get("limit", 5)
        try:
            limit = int(raw_limit)
            payload = compute_persona_leaderboard(limit=limit)
        except (ValueError, TypeError) as exc:
            logger.warning("Rejected leaderboard request due to invalid limit.", extra={"limit": raw_limit})
            return JsonResponse({"error": str(exc)}, status=400)

        data = payload.as_dict()
        if not data["results"]:
            data["message"] = _("No public personas have recorded metrics yet.")
        return JsonResponse(data)


# TODO(P2, 2d): Expand the leaderboard with time-window filtering once rolling
# analytics snapshots become available from the pipeline. (Tracked in TASKLIST.md:
# TK-20250310-005.)
