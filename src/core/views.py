"""Core application views for persona progression and status reporting."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from core.forms import KnowledgeForm, MeaningForm, WillForm, WisdomForm
from core.health import build_health_report
from core.models import Knowledge, Meaning, Will, Wisdom
from core.services import build_system_status
from core.utils import (
    calculate_knowledge,
    calculate_meaning,
    calculate_will,
    calculate_wisdom,
)
from users.forms import ProfileCompletionForm, UserRegistrationForm

CORE_TEMPLATE = "app/core.html"


def _render_core_page(
    request: HttpRequest, *, mode: str, context: dict[str, Any] | None = None
) -> HttpResponse:
    """Render the shared core template with the supplied ``mode`` and context."""

    payload: dict[str, Any] = {"mode": mode}
    if context:
        payload.update(context)
    payload.setdefault("page_title", "yayay")
    return render(request, CORE_TEMPLATE, payload)


def landing_page(request: HttpRequest) -> HttpResponse:
    """Display the marketing landing page for unauthenticated visitors."""

    return _render_core_page(
        request,
        mode="landing",
        context={"page_title": "Welcome to yayay"},
    )


def register(request: HttpRequest) -> HttpResponse:
    """Handle account registration, redirecting to profile completion on success."""

    if request.method == "POST":
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect("core:complete_profile")
    else:
        form = UserRegistrationForm()
    return _render_core_page(
        request,
        mode="register",
        context={"form": form, "page_title": "Create your account"},
    )


@login_required
def complete_profile(request: HttpRequest) -> HttpResponse:
    """Collect the remaining profile information for a newly registered user."""

    if request.method == "POST":
        form = ProfileCompletionForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            return redirect("core:dashboard")
    else:
        form = ProfileCompletionForm(instance=request.user)
    return _render_core_page(
        request,
        mode="complete_profile",
        context={"form": form, "page_title": "Complete your profile"},
    )


@login_required
def create_will(request: HttpRequest) -> HttpResponse:
    """Create a new will entry owned by the authenticated user."""

    if request.method == "POST":
        form = WillForm(request.POST)
        if form.is_valid():
            will = form.save(commit=False)
            will.user = request.user
            will.save()
            return redirect("core:dashboard")
    else:
        form = WillForm()
    return _render_core_page(
        request,
        mode="create_will",
        context={"form": form, "page_title": "Create will"},
    )


@login_required
def create_meaning(request: HttpRequest, will_id: int) -> HttpResponse:
    """Add a meaning that belongs to one of the user's will records."""

    will = get_object_or_404(Will, id=will_id, user=request.user)
    if request.method == "POST":
        form = MeaningForm(request.POST)
        if form.is_valid():
            meaning = form.save(commit=False)
            meaning.will = will
            meaning.save()
            return redirect("core:dashboard")
    else:
        form = MeaningForm()
    return _render_core_page(
        request,
        mode="create_meaning",
        context={"form": form, "will": will, "page_title": "Create meaning"},
    )


@login_required
def create_knowledge(request: HttpRequest, meaning_id: int) -> HttpResponse:
    """Record knowledge linked to one of the user's meaning entries."""

    meaning = get_object_or_404(Meaning, id=meaning_id, will__user=request.user)
    if request.method == "POST":
        form = KnowledgeForm(request.POST)
        if form.is_valid():
            knowledge = form.save(commit=False)
            knowledge.meaning = meaning
            knowledge.save()
            return redirect("core:dashboard")
    else:
        form = KnowledgeForm()
    return _render_core_page(
        request,
        mode="create_knowledge",
        context={"form": form, "meaning": meaning, "page_title": "Create knowledge"},
    )


@login_required
def create_wisdom(request: HttpRequest, knowledge_id: int) -> HttpResponse:
    """Attach a wisdom insight to one of the user's knowledge entries."""

    knowledge = get_object_or_404(
        Knowledge, id=knowledge_id, meaning__will__user=request.user
    )
    if request.method == "POST":
        form = WisdomForm(request.POST)
        if form.is_valid():
            wisdom = form.save(commit=False)
            wisdom.knowledge = knowledge
            wisdom.save()
            return redirect("core:dashboard")
    else:
        form = WisdomForm()
    return _render_core_page(
        request,
        mode="create_wisdom",
        context={"form": form, "knowledge": knowledge, "page_title": "Create wisdom"},
    )


@login_required
def dashboard(request: HttpRequest) -> HttpResponse:
    """Show the aggregated progress metrics for the current user."""

    will_score = calculate_will(request.user)
    meaning_score = calculate_meaning(request.user)
    knowledge_score = calculate_knowledge(request.user)
    wisdom_score = calculate_wisdom(request.user)

    metrics_state = getattr(settings, "METRICS_STATE", None)
    tracing_state = getattr(settings, "TRACING_STATE", None)
    extensions = getattr(settings, "REGISTERED_EXTENSIONS", ())
    
    if metrics_state is None or tracing_state is None:
        # During testing or when settings are not fully loaded, create dummy states
        from core.observability.metrics import MetricsState, MetricsConfig
        from core.observability.tracing import TracingState, TracingConfig
        
        if metrics_state is None:
            metrics_config = MetricsConfig(
                enabled=settings.PROJECT_SETTINGS_PROFILE.metrics_enabled,
                service_name="yayay",
                default_labels={},
                endpoint_enabled=settings.PROJECT_SETTINGS_PROFILE.metrics_endpoint_enabled,
                endpoint_path="/observability/metrics/",
                endpoint_auth_token=None,
                multiprocess_mode="disabled",
                multiprocess_directory=None,
                include_runtime_metrics=False,
                request_duration_buckets=(0.25, 1.0),
            )
            metrics_state = MetricsState(
                config=metrics_config,
                registry=None,
                request_total=None,
                request_latency=None,
                request_in_flight=None,
                default_labels=None,
            )
        
        if tracing_state is None:
            tracing_config = TracingConfig(
                enabled=settings.PROJECT_SETTINGS_PROFILE.tracing_enabled,
                service_name="yayay",
                service_namespace=None,
                environment=None,
                exporter_endpoint=None,
                exporter_timeout=5.0,
                exporter_headers={},
                instrument_django=True,
                sampler_ratio=0.5,
            )
            tracing_state = TracingState(
                config=tracing_config,
                provider=None,
                instrumentor=None,
                span_processor=None,
            )

    status = build_system_status(
        settings.PROJECT_SETTINGS_PROFILE,
        metrics_state,
        tracing_state,
        extensions,
    )

    return _render_core_page(
        request,
        mode="dashboard",
        context={
            "will": will_score,
            "meaning": meaning_score,
            "knowledge": knowledge_score,
            "wisdom": wisdom_score,
            "system_status": status,
            "page_title": "Dashboard",
        },
    )


def error_404(request: HttpRequest, exception: Exception) -> HttpResponse:
    """Render the custom 404 page with the missing path in context."""

    return render(
        request,
        "errors/404.html",
        {"request_path": request.path},
        status=404,
    )


def error_500(request: HttpRequest) -> HttpResponse:
    """Render the custom 500 template for unexpected errors."""

    return render(request, "errors/500.html", status=500)


class HealthCheckView(View):
    """Return the aggregated health report for load balancers and monitors."""

    http_method_names = ["get"]

    def get(
        self, request: HttpRequest, *args: Any, **kwargs: Any
    ) -> JsonResponse:  # noqa: D401
        report = build_health_report()
        payload = report.to_dict()
        http_status = 503 if payload.get("status") == "error" else 200
        response = JsonResponse(payload, status=http_status)
        response["Cache-Control"] = "no-store"
        return response
