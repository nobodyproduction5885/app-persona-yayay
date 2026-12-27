"""Helpers for assembling a cohesive observability snapshot."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib import metadata
from typing import Any

from django.conf import settings

from core.health import collect_health_data
from core.observability.metrics import MetricsState, current_state as metrics_current_state
from core.observability.tracing import TracingState, current_state as tracing_current_state
from core.extensions.registry import ExtensionHandle, get_extension_handles


@dataclass(slots=True)
class ObservabilitySnapshot:
    """A structured view of runtime telemetry configuration and health."""

    generated_at: str
    service: Mapping[str, Any]
    environment: Mapping[str, Any]
    metrics: Mapping[str, Any]
    tracing: Mapping[str, Any]
    health: Mapping[str, Any]
    extensions: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert the snapshot into a JSON-safe dictionary."""

        return {
            "generated_at": self.generated_at,
            "service": dict(self.service),
            "environment": dict(self.environment),
            "metrics": dict(self.metrics),
            "tracing": dict(self.tracing),
            "health": dict(self.health),
            "extensions": [dict(handle) for handle in self.extensions],
        }


def _resolve_metrics_state(state: MetricsState | None) -> MetricsState | None:
    if state is not None:
        return state
    candidate: Any | None = getattr(settings, "METRICS_STATE", None)
    if isinstance(candidate, MetricsState):
        return candidate
    try:
        return metrics_current_state()
    except RuntimeError:
        return None


def _resolve_tracing_state(state: TracingState | None) -> TracingState | None:
    if state is not None:
        return state
    candidate: Any | None = getattr(settings, "TRACING_STATE", None)
    if isinstance(candidate, TracingState):
        return candidate
    try:
        return tracing_current_state()
    except RuntimeError:
        return None


def _resolve_extensions(extensions: Iterable[ExtensionHandle] | None) -> tuple[ExtensionHandle, ...]:
    if extensions is not None:
        return tuple(extensions)
    return get_extension_handles()


def _service_metadata() -> dict[str, Any]:
    debug = bool(getattr(settings, "DEBUG", False))
    environment = "development" if debug else "production"
    profile = getattr(settings, "settings_profile", None)
    if profile is not None:
        environment = getattr(profile, "tracing_environment", environment) or environment
    try:
        version = metadata.version("yayay")
    except metadata.PackageNotFoundError:
        version = "0.0.0"
    return {
        "name": "yayay",
        "version": version,
        "debug": debug,
        "environment": environment,
    }


def _environment_metadata() -> dict[str, Any]:
    request_id_header = getattr(settings, "REQUEST_ID_HEADER", "X-Request-ID")
    allowed_hosts = list(getattr(settings, "ALLOWED_HOSTS", []))
    timezone_setting = getattr(settings, "TIME_ZONE", "UTC")
    return {
        "request_id_header": request_id_header,
        "allowed_hosts": allowed_hosts,
        "time_zone": timezone_setting,
    }


def _metrics_payload(state: MetricsState | None) -> dict[str, Any]:
    if state is None or not state.enabled:
        return {"enabled": False}
    config = state.config
    payload: dict[str, Any] = {
        "enabled": state.enabled,
        "service_name": config.service_name,
        "endpoint_enabled": config.endpoint_enabled,
        "endpoint_path": config.endpoint_path,
        "default_labels": dict(config.default_labels or {}),
        "include_runtime_metrics": config.include_runtime_metrics,
        "multiprocess_mode": config.multiprocess_mode,
    }
    if config.endpoint_auth_token:
        payload["auth_token_configured"] = True
    if config.multiprocess_directory is not None:
        payload["multiprocess_directory"] = str(config.multiprocess_directory)
    return payload


def _tracing_payload(state: TracingState | None) -> dict[str, Any]:
    if state is None or not state.enabled:
        return {"enabled": False}
    config = state.config
    payload: dict[str, Any] = {
        "enabled": state.enabled,
        "service_name": config.service_name,
        "environment": config.environment,
        "exporter_endpoint": config.exporter_endpoint,
        "instrument_django": config.instrument_django,
        "sampler_ratio": config.sampler_ratio,
    }
    if config.exporter_headers:
        payload["exporter_headers"] = dict(config.exporter_headers)
    return payload


def _extension_payload(handles: Iterable[ExtensionHandle]) -> list[dict[str, Any]]:
    payload: list[dict[str, Any]] = []
    for handle in handles:
        manifest = handle.manifest
        extension = handle.instance
        payload.append(
            {
                "key": extension.key,
                "name": extension.name,
                "version": extension.version,
                "description": extension.description,
                "import_path": manifest.import_path,
                "sources": list(manifest.sources),
            }
        )
    return payload


def collect_snapshot(
    *,
    metrics_state: MetricsState | None = None,
    tracing_state: TracingState | None = None,
    extensions: Iterable[ExtensionHandle] | None = None,
    health_payload: Mapping[str, Any] | None = None,
) -> ObservabilitySnapshot:
    """Aggregate observability signals into a snapshot for APIs and tooling."""

    resolved_metrics = _resolve_metrics_state(metrics_state)
    resolved_tracing = _resolve_tracing_state(tracing_state)
    resolved_extensions = _resolve_extensions(extensions)
    if health_payload is None:
        health = dict(collect_health_data())
    else:
        health = dict(health_payload)

    snapshot = ObservabilitySnapshot(
        generated_at=datetime.now(UTC).isoformat(),
        service=_service_metadata(),
        environment=_environment_metadata(),
        metrics=_metrics_payload(resolved_metrics),
        tracing=_tracing_payload(resolved_tracing),
        health=health,
        extensions=_extension_payload(resolved_extensions),
    )
    return snapshot


__all__ = [
    "ObservabilitySnapshot",
    "collect_snapshot",
]

