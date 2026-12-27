"""Reference collectives extension exporting membership audit latency."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from django.db.models.signals import post_delete, post_save
from django.utils import timezone
from prometheus_client import Gauge

from core.observability.metrics import MetricsState

from ...health import CollectivesHealthConfig
from ...models import CollectiveMembershipAudit
from ..base import CollectiveExtension, CollectiveExtensionContext

__all__ = ["CollectiveAuditLatencyExtension"]


_LOGGER = logging.getLogger(__name__)


class CollectiveAuditLatencyExtension(CollectiveExtension):
    """Publish a Prometheus gauge showing the age of the latest audit."""

    key = "collectives.extension.audit_latency"
    name = "Collective Audit Latency Monitor"
    version = "1.0.0"
    description = "Exports a gauge tracking membership audit staleness."

    _dispatch_uid = "collectives.audit_latency_extension"
    _dispatch_uid_delete = f"{_dispatch_uid}.delete"

    def __init__(self) -> None:
        super().__init__()
        self._gauge: Gauge | None = None
        self._metrics_state: MetricsState | None = None
        self._default_labels: dict[str, str] = {}
        self._config = CollectivesHealthConfig()
        self._receiver: Callable[..., None] | None = None

    def setup_collective(self, context: CollectiveExtensionContext) -> None:
        self._metrics_state = context.extension.metrics
        self._config = CollectivesHealthConfig.from_settings(context.extension.settings)
        if not self._metrics_state.enabled:
            _LOGGER.info("collectives.audit_latency: metrics disabled; skipping gauge registration")
            return
        try:
            kwargs = self._metrics_state.metric_kwargs()
        except RuntimeError:
            _LOGGER.warning("collectives.audit_latency: metrics registry unavailable")
            return

        default_labels = self._metrics_state.default_labels or {}
        labelnames = tuple(default_labels.keys())
        self._gauge = Gauge(
            "collective_membership_audit_age_seconds",
            "Age of the latest collective membership audit in seconds.",
            labelnames=labelnames,
            **kwargs,
        )
        self._default_labels = default_labels
        self._receiver = lambda **_: self.refresh_metric()
        post_save.connect(
            self._receiver,
            sender=CollectiveMembershipAudit,
            dispatch_uid=self._dispatch_uid,
            weak=False,
        )
        post_delete.connect(
            self._receiver,
            sender=CollectiveMembershipAudit,
            dispatch_uid=self._dispatch_uid_delete,
            weak=False,
        )
        self.refresh_metric()

    def teardown_collective(self) -> None:
        if self._receiver is not None:
            post_save.disconnect(
                self._receiver, sender=CollectiveMembershipAudit, dispatch_uid=self._dispatch_uid
            )
            post_delete.disconnect(
                self._receiver,
                sender=CollectiveMembershipAudit,
                dispatch_uid=self._dispatch_uid_delete,
            )
            self._receiver = None
        self._gauge = None
        self._metrics_state = None
        self._default_labels = {}

    def refresh_metric(self) -> None:
        if self._gauge is None:
            return
        latest = (
            CollectiveMembershipAudit.objects.only("created_at")
            .order_by("-created_at")
            .values_list("created_at", flat=True)
            .first()
        )
        if latest is None:
            age_seconds = float("nan")
        else:
            age_seconds = max((timezone.now() - latest).total_seconds(), 0.0)
            if age_seconds > self._config.audit_max_age_minutes * 60:
                _LOGGER.warning(
                    "collectives.audit_latency: audit age %.0fs exceeds threshold %sm",
                    age_seconds,
                    self._config.audit_max_age_minutes,
                )
        labels = self._default_labels or {}
        try:
            if labels:
                self._gauge.labels(**labels).set(age_seconds)
            else:
                self._gauge.set(age_seconds)
        except Exception:  # pragma: no cover - defensive guard against metric misuse
            _LOGGER.exception("collectives.audit_latency: failed to update gauge")

    def serialize_state(self) -> dict[str, Any]:  # pragma: no cover - optional debugging helper
        return {
            "gauge": bool(self._gauge),
            "default_labels": dict(self._default_labels),
            "threshold_minutes": self._config.audit_max_age_minutes,
        }
