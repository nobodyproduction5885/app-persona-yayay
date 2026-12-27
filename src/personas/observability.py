"""Observability helpers for persona preference workflows."""

from __future__ import annotations

from dataclasses import dataclass
from threading import RLock
from typing import Literal

from prometheus_client import CollectorRegistry, Counter, Histogram
from opentelemetry import trace

from core.observability.events import EventEmitter, current_emitter
from core.observability.metrics import (
    MetricsState,
    current_state as metrics_current_state,
    metrics_enabled,
)
from core.observability.tracing import TracingState, current_state as tracing_current_state

__all__ = [
    "record_persona_created",
    "record_persona_updated",
    "record_persona_deleted",
    "record_persona_operation",
]


Operation = Literal["create", "update", "delete"]
Outcome = Literal["success", "error"]


@dataclass(slots=True)
class _PersonaMetrics:
    created: Counter
    updated: Counter
    deleted: Counter
    write_latency: Histogram
    default_labels: dict[str, str]
    registry: CollectorRegistry


_METRICS_LOCK = RLock()
_METRICS: _PersonaMetrics | None = None


def _safe_metrics_state() -> MetricsState | None:
    if not metrics_enabled():
        return None
    try:
        return metrics_current_state()
    except RuntimeError:
        return None


def _ensure_metrics() -> _PersonaMetrics | None:
    state = _safe_metrics_state()
    if state is None:
        return None

    global _METRICS
    with _METRICS_LOCK:
        if _METRICS is not None and _METRICS.registry is state.registry:
            return _METRICS

        kwargs = state.metric_kwargs()
        default_labels = dict(state.default_labels or {})
        extra_label_names = tuple(default_labels.keys())
        created = Counter(
            "personas_created_total",
            "Number of persona records created.",
            labelnames=("outcome", *extra_label_names),
            **kwargs,
        )
        updated = Counter(
            "personas_updated_total",
            "Number of persona records updated.",
            labelnames=("outcome", *extra_label_names),
            **kwargs,
        )
        deleted = Counter(
            "personas_deleted_total",
            "Number of persona records deleted.",
            labelnames=("outcome", *extra_label_names),
            **kwargs,
        )
        write_latency = Histogram(
            "personas_write_duration_seconds",
            "Duration of persona write operations in seconds.",
            labelnames=("operation", "outcome", *extra_label_names),
            **kwargs,
        )

        _METRICS = _PersonaMetrics(
            created=created,
            updated=updated,
            deleted=deleted,
            write_latency=write_latency,
            default_labels=default_labels,
            registry=state.registry,
        )
        return _METRICS


def _safe_tracing_state() -> TracingState | None:
    try:
        state = tracing_current_state()
    except RuntimeError:
        return None
    if not state.enabled:
        return None
    return state


def _safe_emitter() -> EventEmitter | None:
    try:
        return current_emitter()
    except RuntimeError:
        return None


def record_persona_operation(
    operation: Operation,
    *,
    persona_id: int,
    user_id: int,
    elapsed_ms: float,
    outcome: Outcome = "success",
) -> None:
    """Emit metrics, spans, and events for a persona write operation."""

    metrics = _ensure_metrics()
    if metrics is not None:
        seconds = max(elapsed_ms / 1000.0, 0.0)
        labels = {"outcome": outcome, **metrics.default_labels}
        latency_labels = {"operation": operation, **labels}
        metrics.write_latency.labels(**latency_labels).observe(seconds)
        if operation == "create":
            metrics.created.labels(**labels).inc()
        elif operation == "update":
            metrics.updated.labels(**labels).inc()
        elif operation == "delete":
            metrics.deleted.labels(**labels).inc()

    tracing_state = _safe_tracing_state()
    if tracing_state is not None:
        tracer = trace.get_tracer("personas.observability")
        span_name = f"personas.preferences.{operation}"
        with tracer.start_as_current_span(span_name) as span:
            span.set_attribute("persona.id", int(persona_id))
            span.set_attribute("persona.user_id", int(user_id))
            span.set_attribute("persona.operation", operation)
            span.set_attribute("persona.outcome", outcome)
            span.set_attribute("persona.elapsed_ms", float(elapsed_ms))

    emitter = _safe_emitter()
    if emitter is not None:
        severity = "error" if outcome == "error" else "info"
        emitter.emit(
            f"personas.preferences.{operation}",
            severity=severity,
            payload={
                "persona_id": persona_id,
                "user_id": user_id,
                "elapsed_ms": elapsed_ms,
                "outcome": outcome,
            },
            context={"module": "personas", "operation": operation},
        )


def record_persona_created(*, persona_id: int, user_id: int, elapsed_ms: float) -> None:
    """Record observability signals for persona creation."""

    record_persona_operation(
        "create",
        persona_id=persona_id,
        user_id=user_id,
        elapsed_ms=elapsed_ms,
        outcome="success",
    )


def record_persona_updated(*, persona_id: int, user_id: int, elapsed_ms: float) -> None:
    """Record observability signals for persona updates."""

    record_persona_operation(
        "update",
        persona_id=persona_id,
        user_id=user_id,
        elapsed_ms=elapsed_ms,
        outcome="success",
    )


def record_persona_deleted(*, persona_id: int, user_id: int, elapsed_ms: float) -> None:
    """Record observability signals for persona deletions."""

    record_persona_operation(
        "delete",
        persona_id=persona_id,
        user_id=user_id,
        elapsed_ms=elapsed_ms,
        outcome="success",
    )

