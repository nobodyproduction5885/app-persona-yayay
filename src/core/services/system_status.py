"""Helpers that expose runtime system status for dashboards and tooling."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime

from django.utils import timezone

from core.configuration import ProjectSettings
from core.extensions.registry import ExtensionHandle
from core.observability.metrics import MetricsState
from core.observability.tracing import TracingState


@dataclass(frozen=True, slots=True)
class StatusItem:
    """Represent a single system capability and its current state."""

    key: str
    label: str
    value: str
    status: str
    description: str | None = None

    def to_payload(self) -> dict[str, str]:
        """Serialise the status item for JSON responses and logging."""

        payload = {
            "key": self.key,
            "label": self.label,
            "value": self.value,
            "status": self.status,
        }
        if self.description:
            payload["description"] = self.description
        return payload


@dataclass(frozen=True, slots=True)
class SystemStatus:
    """Container describing overall platform health metadata."""

    generated_at: datetime
    items: Sequence[StatusItem]

    def to_payload(self) -> dict[str, object]:
        """Serialise the snapshot into a JSON-compatible structure."""

        return {
            "generated_at": self.generated_at.isoformat(),
            "items": [item.to_payload() for item in self.items],
        }


def _bool_to_value(
    enabled: bool, *, true_label: str = "Enabled", false_label: str = "Disabled"
) -> str:
    return true_label if enabled else false_label


def build_system_status(
    settings_profile: ProjectSettings,
    metrics_state: MetricsState,
    tracing_state: TracingState,
    extensions: Iterable[ExtensionHandle] | None = None,
) -> SystemStatus:
    """Build a structured snapshot describing operational features.

    Parameters
    ----------
    settings_profile:
        The loaded :class:`ProjectSettings` instance representing the current
        configuration. It supplies cache, email, and extension metadata.
    metrics_state:
        The active metrics state initialised by :func:`init_metrics`.
    tracing_state:
        The active tracing state initialised by :func:`init_tracing`.
    extensions:
        Iterable of loaded extension handles. The helper gracefully handles
        ``None`` by treating it as an empty sequence.
    """

    generated_at = timezone.now()
    extension_handles: tuple[ExtensionHandle, ...] = tuple(extensions or ())

    email_config = settings_profile.email_settings()
    cache_config = settings_profile.cache_settings()
    cache_backend = cache_config.get("default", {}).get("BACKEND", "unknown")
    celery_broker = settings_profile.resolved_celery_broker()
    collectives_extensions = settings_profile.collectives_extension_import_paths()

    items: list[StatusItem] = []

    items.append(
        StatusItem(
            key="debug",
            label="Debug Mode",
            value=_bool_to_value(settings_profile.debug),
            status="attention" if settings_profile.debug else "ok",
            description="Django DEBUG should be disabled in production.",
        )
    )

    items.append(
        StatusItem(
            key="emails",
            label="Email Delivery",
            value=_bool_to_value(settings_profile.send_emails),
            status="ok" if settings_profile.send_emails else "attention",
            description=f"Backend: {email_config.backend}",
        )
    )

    metrics_enabled = metrics_state.enabled
    metrics_export = metrics_state.config.endpoint_enabled and metrics_state.enabled
    metrics_description = (
        f"Endpoint: {metrics_state.config.endpoint_path}" if metrics_export else "Endpoint disabled"
    )
    items.append(
        StatusItem(
            key="metrics",
            label="Metrics",
            value=_bool_to_value(metrics_enabled),
            status="ok" if metrics_enabled else "attention",
            description=metrics_description,
        )
    )

    items.append(
        StatusItem(
            key="metrics_export",
            label="Metrics Export",
            value=_bool_to_value(metrics_state.config.endpoint_enabled),
            status="ok" if metrics_state.config.endpoint_enabled else "attention",
            description=(
                "Authenticated: "
                + _bool_to_value(
                    bool(metrics_state.config.endpoint_auth_token),
                    true_label="Yes",
                    false_label="No",
                )
            ),
        )
    )

    items.append(
        StatusItem(
            key="tracing",
            label="Tracing",
            value=_bool_to_value(tracing_state.enabled),
            status="ok" if tracing_state.enabled else "attention",
            description="Exporter configured"
            if tracing_state.config.exporter_endpoint
            else "No exporter configured",
        )
    )

    items.append(
        StatusItem(
            key="cache",
            label="Cache Backend",
            value=cache_backend,
            status="ok",
            description="Derived from ProjectSettings.cache_settings()",
        )
    )

    items.append(
        StatusItem(
            key="celery",
            label="Celery Broker",
            value=celery_broker,
            status="ok",
            description="Resolved via ProjectSettings.resolved_celery_broker()",
        )
    )

    items.append(
        StatusItem(
            key="extensions",
            label="Extensions",
            value=str(len(extension_handles)),
            status="ok",
            description=", ".join(handle.name for handle in extension_handles) or "None loaded",
        )
    )

    items.append(
        StatusItem(
            key="collectives_extensions",
            label="Collectives Extensions",
            value=str(len(collectives_extensions)),
            status="ok",
            description=", ".join(collectives_extensions) or "None configured",
        )
    )

    items.append(
        StatusItem(
            key="collectives_audit",
            label="Collectives Audit Freshness",
            value=f"{settings_profile.collectives_audit_max_age_minutes} minutes",
            status="ok",
            description="Maximum allowed age for audit data before health checks fail.",
        )
    )

    return SystemStatus(generated_at=generated_at, items=tuple(items))


def system_status_to_payload(status: SystemStatus) -> dict[str, object]:
    """Return a JSON-serialisable representation of ``status``."""

    return status.to_payload()
