"""Views for exporting observability telemetry."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import cast

from django.conf import settings
from django.http import (
    HttpRequest,
    HttpResponse,
    HttpResponseForbidden,
    HttpResponseNotFound,
    JsonResponse,
)
from django.utils import timezone
from django.views import View

from core.configuration import ProjectSettings
from core.extensions.catalog import build_catalog
from core.extensions.registry import ExtensionHandle
from core.health import build_health_report
from core.services import build_system_status, system_status_to_payload

from .metrics import MetricsState, metrics_enabled, render_prometheus_metrics
from .snapshot import collect_snapshot
from .tracing import TracingState


def _disable_caching(response: HttpResponse) -> HttpResponse:
    """Apply headers that prevent clients from caching the response."""

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


def _minimal_system_status_profile() -> ProjectSettings:
    """Return the side-effect-free profile used when startup state is unavailable."""

    return ProjectSettings(
        _env_file=None,
        metrics_enabled=False,
        metrics_endpoint_enabled=False,
        metrics_include_runtime_metrics=False,
        tracing_enabled=False,
        tracing_instrument_django=False,
        collectives_extensions=[],
        collectives_extensions_autodiscover=False,
    )


def resolve_system_status_dependencies(
    django_settings: object = settings,
) -> tuple[
    ProjectSettings,
    MetricsState,
    TracingState,
    tuple[ExtensionHandle, ...],
]:
    """Resolve system-status inputs without mutating global observability state."""

    profile = getattr(django_settings, "PROJECT_SETTINGS_PROFILE", None)
    if not isinstance(profile, ProjectSettings):
        profile = getattr(django_settings, "settings_profile", None)
    if not isinstance(profile, ProjectSettings):
        profile = _minimal_system_status_profile()

    base_dir = Path(getattr(django_settings, "BASE_DIR", Path.cwd()))

    metrics_state = getattr(django_settings, "METRICS_STATE", None)
    if not isinstance(metrics_state, MetricsState):
        metrics_config = replace(
            profile.metrics_config(base_dir),
            enabled=False,
            endpoint_enabled=False,
        )
        metrics_state = MetricsState(
            config=metrics_config,
            registry=None,
            request_total=None,
            request_latency=None,
            request_in_flight=None,
            default_labels=metrics_config.default_labels or None,
        )

    tracing_state = getattr(django_settings, "TRACING_STATE", None)
    if not isinstance(tracing_state, TracingState):
        tracing_config = replace(profile.tracing_config(), enabled=False)
        tracing_state = TracingState(
            config=tracing_config,
            provider=None,
            instrumentor=None,
            span_processor=None,
        )

    raw_extensions = getattr(django_settings, "REGISTERED_EXTENSIONS", ()) or ()
    extensions = cast(tuple[ExtensionHandle, ...], tuple(raw_extensions))
    return profile, metrics_state, tracing_state, extensions


class PrometheusMetricsView(View):
    """Expose Prometheus metrics when the feature toggle permits it."""

    http_method_names = ["get"]

    def _is_authorised(self, request: HttpRequest) -> bool:
        token: str | None = getattr(settings, "METRICS_EXPORT_AUTH_TOKEN", None)
        if not token:
            return True
        header = request.headers.get("Authorization")
        if header and header.startswith("Bearer "):
            presented = header.removeprefix("Bearer ").strip()
            return presented == token
        query_token = request.GET.get("token")
        return query_token == token

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        if not metrics_enabled() or not getattr(settings, "METRICS_EXPORT_ENABLED", False):
            return HttpResponseNotFound()
        if not self._is_authorised(request):
            return HttpResponseForbidden("metrics access denied")

        payload, content_type = render_prometheus_metrics()
        response = HttpResponse(payload, content_type=content_type)
        return _disable_caching(response)


class HeartbeatView(View):
    """Return a lightweight heartbeat for load balancers and uptime checks."""

    http_method_names = ["get"]

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:  # noqa: D401
        payload = {"status": "ok", "timestamp": timezone.now().isoformat()}
        response = JsonResponse(payload, status=200)
        return _disable_caching(response)


class StatusView(View):
    """Expose the full observability snapshot for operators."""

    http_method_names = ["get"]

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:  # noqa: D401
        snapshot = collect_snapshot()
        response = JsonResponse(snapshot.to_dict(), status=200)
        return _disable_caching(response)


class SystemStatusView(View):
    """Expose the dashboard system status card as structured JSON."""

    http_method_names = ["get"]

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:  # noqa: D401
        profile, metrics_state, tracing_state, extensions = resolve_system_status_dependencies()
        status = build_system_status(profile, metrics_state, tracing_state, extensions)
        payload = system_status_to_payload(status)

        response = JsonResponse(payload, status=200)
        return _disable_caching(response)


class ReadinessView(View):
    """Return health probe results with readiness semantics."""

    http_method_names = ["get"]

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:  # noqa: D401
        report = build_health_report()
        payload = report.to_dict()
        status = 200 if report.status == "ok" else 503
        response = JsonResponse(payload, status=status)
        return _disable_caching(response)


class DiagnosticsView(View):
    """Return instrumentation metadata without executing heavy health probes."""

    http_method_names = ["get"]

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:  # noqa: D401
        snapshot = collect_snapshot(health_payload={"status": "uncollected"})
        payload = snapshot.to_dict()
        diagnostics = {
            "generated_at": payload["generated_at"],
            "service": payload["service"],
            "environment": payload["environment"],
            "metrics": payload["metrics"],
            "tracing": payload["tracing"],
            "extensions": payload["extensions"],
        }
        response = JsonResponse(diagnostics, status=200)
        return _disable_caching(response)


class ExtensionCatalogView(View):
    """Expose the extension catalog so operators can audit registrations."""

    http_method_names = ["get"]

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:  # noqa: D401
        catalog = build_catalog(settings.PROJECT_SETTINGS_PROFILE)
        payload = catalog.to_dict()
        response = JsonResponse(payload, status=200)
        return _disable_caching(response)
