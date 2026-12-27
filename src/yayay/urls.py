# yayay/urls.py
"""Project URL configuration wiring domain apps and optional tooling."""

import sys

from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from core.observability.views import PrometheusMetricsView
from core.views import HealthCheckView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("home.urls", namespace="home")),
    path("accounts/", include("allauth.urls")),
    path("core/", include("core.urls")),
    path("users/", include("users.urls")),
    path("collectives/", include("collectives.urls")),
    path("personas/", include("personas.urls")),
    path("content/", include("content.urls", namespace="content")),
    path("social/", include("social.urls")),
    path("prompts/", include("prompts.urls")),
    path("metrics/", include("metrics.urls")),
    path("leveling/", include("leveling.urls")),
    path("transactions/", include("transactions.urls", namespace="transactions")),
    path("observability/", include("core.observability.urls", namespace="observability")),
    path("health/", HealthCheckView.as_view(), name="health"),
]

if getattr(settings, "METRICS_EXPORT_ENABLED", False):
    metrics_pattern = settings.METRICS_EXPORT_PATH.lstrip("/")
    urlpatterns.append(
        path(metrics_pattern, PrometheusMetricsView.as_view(), name="observability-metrics")
    )

if getattr(settings, "ENABLE_DEBUG_TOOLBAR", False):
    import debug_toolbar

    urlpatterns = [
        path("__debug__/", include(debug_toolbar.urls)),
    ] + urlpatterns

handler404 = "core.views.error_404"
handler500 = "core.views.error_500"
