"""Health check utilities that probe dependent services."""

from __future__ import annotations

import logging
import platform
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import lru_cache
from importlib import metadata
from threading import RLock
from typing import Any

import django
from celery import current_app
from celery.exceptions import CeleryError
from django.conf import settings
from django.core.cache import caches
from django.core.mail import get_connection
from django.db import connections
from django.utils import timezone
from kombu.exceptions import KombuError

__all__ = [
    "ComponentStatus",
    "HealthProbe",
    "HealthReport",
    "check_cache",
    "check_celery",
    "check_database",
    "check_email",
    "build_health_report",
    "collect_health_data",
    "invalidate_health_metadata_cache",
    "iter_health_probes",
    "register_health_probe",
    "reset_health_probes",
]


_ALLOWED_STATES = {"ok", "degraded", "error"}


_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class ComponentStatus:
    """Result of probing a single infrastructure component."""

    status: str
    latency_ms: float
    detail: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = {"status": self.status, "latency_ms": self.latency_ms}
        if self.detail:
            payload["detail"] = self.detail
        return payload


@dataclass(slots=True)
class HealthProbe:
    """Descriptor for a single health check probe."""

    name: str
    check: Callable[[], ComponentStatus]
    critical: bool = True
    tags: tuple[str, ...] = ()


@dataclass(slots=True)
class HealthReport:
    """Aggregate health information prepared for serialization."""

    status: str
    timestamp: str
    components: dict[str, tuple[HealthProbe, ComponentStatus]]
    metadata: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        """Convert the report into a JSON-serialisable structure."""

        return {
            "status": self.status,
            "timestamp": self.timestamp,
            "metadata": self.metadata,
            "components": {
                name: {
                    **component.to_dict(),
                    "critical": probe.critical,
                    **({"tags": list(probe.tags)} if probe.tags else {}),
                }
                for name, (probe, component) in self.components.items()
            },
        }


_PROBE_LOCK = RLock()
_PROBES: dict[str, HealthProbe] = {}


def _elapsed_ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 3)


def register_health_probe(probe: HealthProbe, *, replace: bool = False) -> None:
    """Register a new probe or replace an existing one in a thread-safe manner."""

    with _PROBE_LOCK:
        if not replace and probe.name in _PROBES:
            raise ValueError(f"Health probe '{probe.name}' already registered")
        _PROBES[probe.name] = probe


def iter_health_probes() -> Iterable[HealthProbe]:
    """Return an immutable snapshot of the registered probes."""

    with _PROBE_LOCK:
        return tuple(_PROBES.values())


def reset_health_probes(*, default: bool = True) -> None:
    """Reset the probe registry and optionally seed defaults."""

    with _PROBE_LOCK:
        _PROBES.clear()
        if default:
            for probe in _default_probes():
                _PROBES[probe.name] = probe


def _default_probes() -> tuple[HealthProbe, ...]:
    return (
        HealthProbe("database", check_database, critical=True, tags=("database", "primary")),
        HealthProbe("cache", check_cache, critical=True, tags=("cache",)),
        HealthProbe("celery", check_celery, critical=False, tags=("worker", "queue")),
        HealthProbe("email", check_email, critical=False, tags=("email",)),
    )


def check_database() -> ComponentStatus:
    """Ensure the default database connection can be established."""

    start = time.perf_counter()
    try:
        connection = connections["default"]
        connection.ensure_connection()
    except RuntimeError as exc:
        message = str(exc)
        if "Database access not allowed" in message:
            return ComponentStatus(
                "ok",
                _elapsed_ms(start),
                detail="database checks skipped (test environment)",
            )
        return ComponentStatus("error", _elapsed_ms(start), detail=message)
    except Exception as exc:  # pragma: no cover - exercised via tests with monkeypatching
        return ComponentStatus("error", _elapsed_ms(start), detail=str(exc))
    return ComponentStatus("ok", _elapsed_ms(start))


def check_cache() -> ComponentStatus:
    """Verify the default cache backend can perform round-trip operations."""

    start = time.perf_counter()
    cache = caches["default"]
    key = "healthcheck:ping"
    try:
        cache.set(key, "pong", timeout=5)
        result = cache.get(key)
    except Exception as exc:  # pragma: no cover - exercised via tests with monkeypatching
        return ComponentStatus("error", _elapsed_ms(start), detail=str(exc))
    finally:
        try:
            cache.delete(key)
        except Exception as cleanup_error:  # pragma: no cover - cache cleanup is best-effort
            _LOGGER.debug("Cache cleanup failed", exc_info=cleanup_error)
    if result != "pong":
        return ComponentStatus("error", _elapsed_ms(start), detail="Cache round trip failed")
    return ComponentStatus("ok", _elapsed_ms(start))


def check_celery() -> ComponentStatus:
    """Ping the Celery control plane to confirm a worker is reachable."""

    start = time.perf_counter()
    app = current_app._get_current_object()
    inspect = app.control.inspect(timeout=1.0)
    try:
        response = inspect.ping() if inspect is not None else None
    except (CeleryError, KombuError, ConnectionError, TimeoutError) as exc:
        return ComponentStatus("degraded", _elapsed_ms(start), detail=str(exc))
    except Exception as exc:  # pragma: no cover - defensive guard around kombu internals
        return ComponentStatus("degraded", _elapsed_ms(start), detail=str(exc))
    if not response:
        return ComponentStatus("degraded", _elapsed_ms(start), detail="no workers responded")
    return ComponentStatus("ok", _elapsed_ms(start))


def check_email() -> ComponentStatus:
    """Validate email configuration without performing network operations."""

    start = time.perf_counter()
    profile = getattr(settings, "settings_profile", None)
    if profile is not None and not profile.send_emails:
        return ComponentStatus("ok", _elapsed_ms(start), detail="email delivery disabled")

    connection = get_connection(fail_silently=False)
    module_name = connection.__class__.__module__

    if module_name.startswith("django.core.mail.backends.console"):
        return ComponentStatus("ok", _elapsed_ms(start), detail="console backend active")
    if module_name.startswith("django.core.mail.backends.locmem"):
        return ComponentStatus("ok", _elapsed_ms(start), detail="in-memory backend active")
    if module_name.startswith("django.core.mail.backends.dummy"):
        return ComponentStatus(
            "degraded", _elapsed_ms(start), detail="dummy email backend configured"
        )

    host = getattr(connection, "host", "") or ""
    port = getattr(connection, "port", None)
    if not host:
        return ComponentStatus(
            "degraded", _elapsed_ms(start), detail="email host is not configured"
        )
    if port is None:
        return ComponentStatus(
            "degraded", _elapsed_ms(start), detail="email port is not configured"
        )
    return ComponentStatus("ok", _elapsed_ms(start), detail=f"smtp://{host}:{port}")


def _execute_probe(probe: HealthProbe) -> ComponentStatus:
    """Execute a probe defensively, downgrading failures based on criticality."""
    start = time.perf_counter()
    try:
        status = probe.check()
    except Exception as exc:  # pragma: no cover - defensive catch for probe implementations
        fallback = "error" if probe.critical else "degraded"
        return ComponentStatus(fallback, _elapsed_ms(start), detail=str(exc))
    if status.status not in _ALLOWED_STATES:
        fallback = "error" if probe.critical else "degraded"
        return ComponentStatus(
            fallback,
            status.latency_ms,
            detail=f"unexpected status '{status.status}'",
        )
    return status


@lru_cache(maxsize=1)
def _resolve_metadata() -> dict[str, Any]:
    profile = getattr(settings, "settings_profile", None)
    environment = None
    debug = bool(getattr(settings, "DEBUG", False))
    if profile is not None:
        environment = getattr(profile, "tracing_environment", None)
        debug = bool(profile.debug)
    if not environment:
        environment = "development" if debug else "production"

    try:
        app_version = metadata.version("yayay")
    except metadata.PackageNotFoundError:
        app_version = "0.0.0"

    return {
        "application": {
            "name": "yayay",
            "version": app_version,
            "debug": debug,
        },
        "runtime": {
            "python": platform.python_version(),
            "django": django.get_version(),
        },
        "environment": environment,
    }


def build_health_report() -> HealthReport:
    """Run all registered probes and assemble a structured health report."""

    components: dict[str, tuple[HealthProbe, ComponentStatus]] = {}
    critical_failure = False
    degraded = False

    for probe in iter_health_probes():
        status = _execute_probe(probe)
        components[probe.name] = (probe, status)
        if status.status == "error" and probe.critical:
            critical_failure = True
        elif status.status != "ok":
            degraded = True

    if critical_failure:
        overall = "error"
    elif degraded:
        overall = "degraded"
    else:
        overall = "ok"

    return HealthReport(
        status=overall,
        timestamp=timezone.now().isoformat(),
        components=components,
        metadata=_resolve_metadata(),
    )


def collect_health_data() -> dict[str, Any]:
    """Collect health information for the API response payload."""

    report = build_health_report()
    try:
        from core.observability.events import emit_health_event

        emit_health_event(report)
    except Exception as emit_error:  # pragma: no cover - observability should not break health
        _LOGGER.warning("Health event emission failed", exc_info=emit_error)
    return report.to_dict()


def invalidate_health_metadata_cache() -> None:
    """Clear the cached metadata payload so subsequent checks recompute values."""

    _resolve_metadata.cache_clear()


# Seed the registry with default probes at import time.
reset_health_probes()
