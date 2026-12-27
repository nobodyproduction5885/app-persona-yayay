"""URL configuration for observability endpoints."""

from django.urls import path

from .views import (
    DiagnosticsView,
    ExtensionCatalogView,
    HeartbeatView,
    ReadinessView,
    StatusView,
    SystemStatusView,
)

app_name = "observability"

urlpatterns = [
    path("heartbeat/", HeartbeatView.as_view(), name="heartbeat"),
    path("status/", StatusView.as_view(), name="status"),
    path("system-status/", SystemStatusView.as_view(), name="system_status"),
    path("readiness/", ReadinessView.as_view(), name="readiness"),
    path("diagnostics/", DiagnosticsView.as_view(), name="diagnostics"),
    path("extensions/", ExtensionCatalogView.as_view(), name="extensions"),
]

