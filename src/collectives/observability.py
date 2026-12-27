"""Observability helpers for collective membership operations."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from threading import RLock
from typing import Any, Literal

from opentelemetry import trace
from prometheus_client import CollectorRegistry, Counter, Histogram

from core.observability.events import EventEmitter, current_emitter
from core.observability.metrics import (
    MetricsState,
    current_state as metrics_current_state,
    metrics_enabled,
)
from core.observability.tracing import TracingState, current_state as tracing_current_state

__all__ = [
    "record_membership_operation",
    "record_membership_added",
    "record_membership_role_changed",
    "record_membership_removed",
]

Operation = Literal["added", "role_changed", "removed"]
Outcome = Literal["success", "error", "noop"]


_LOGGER = logging.getLogger(__name__)


def _coerce_optional_int(value: Any, *, field: str) -> int | None:
    """Best-effort conversion to ``int`` while swallowing bad inputs."""

    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):  # pragma: no cover - defensive guard
        _LOGGER.warning(
            "collectives.observability: unable to coerce %s to int; dropping attribute",
            field,
        )
        return None


@dataclass(slots=True)
class _MembershipMetrics:
    operations: Counter
    latency: Histogram
    default_labels: dict[str, str]
    registry: CollectorRegistry


_METRICS_LOCK = RLock()
_METRICS: _MembershipMetrics | None = None


def _safe_metrics_state() -> MetricsState | None:
    if not metrics_enabled():
        return None
    try:
        return metrics_current_state()
    except RuntimeError:
        return None


def _ensure_metrics() -> _MembershipMetrics | None:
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
        operations = Counter(
            "collective_membership_operations_total",
            "Number of collective membership operations processed.",
            labelnames=("operation", "outcome", *extra_label_names),
            **kwargs,
        )
        latency = Histogram(
            "collective_membership_operation_duration_seconds",
            "Duration of collective membership operations in seconds.",
            labelnames=("operation", "outcome", *extra_label_names),
            **kwargs,
        )

        _METRICS = _MembershipMetrics(
            operations=operations,
            latency=latency,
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


def record_membership_operation(
    operation: Operation,
    *,
    collective_id: int,
    member_id: int | None,
    actor_id: int | None,
    elapsed_ms: float,
    outcome: Outcome = "success",
) -> None:
    """Emit metrics, tracing spans, and events for a membership change."""

    metrics = _ensure_metrics()
    if metrics is not None:
        try:
            seconds = max(elapsed_ms / 1000.0, 0.0)
            labels = {"operation": operation, "outcome": outcome, **metrics.default_labels}
            metrics.operations.labels(**labels).inc()
            metrics.latency.labels(**labels).observe(seconds)
        except Exception:  # pragma: no cover - defensive guard
            _LOGGER.exception("Failed to emit membership metrics")

    tracing_state = _safe_tracing_state()
    if tracing_state is not None:
        try:
            tracer = trace.get_tracer("collectives.observability")
            span_name = f"collectives.membership.{operation}"
            with tracer.start_as_current_span(span_name) as span:
                safe_collective_id = _coerce_optional_int(collective_id, field="collective_id")
                if safe_collective_id is not None:
                    span.set_attribute("collective.id", safe_collective_id)
                safe_member_id = _coerce_optional_int(member_id, field="member_id")
                if safe_member_id is not None:
                    span.set_attribute("membership.member_id", safe_member_id)
                safe_actor_id = _coerce_optional_int(actor_id, field="actor_id")
                if safe_actor_id is not None:
                    span.set_attribute("membership.actor_id", safe_actor_id)
                span.set_attribute("membership.operation", operation)
                span.set_attribute("membership.outcome", outcome)
                span.set_attribute("membership.elapsed_ms", float(elapsed_ms))
        except Exception:  # pragma: no cover - defensive guard
            _LOGGER.exception("Failed to emit membership tracing span")

    emitter = _safe_emitter()
    if emitter is not None:
        try:
            severity = "error" if outcome == "error" else "info"
            safe_member_id = _coerce_optional_int(member_id, field="member_id")
            safe_actor_id = _coerce_optional_int(actor_id, field="actor_id")
            emitter.emit(
                f"collectives.membership.{operation}",
                severity=severity,
                payload={
                    "collective_id": collective_id,
                    "member_id": safe_member_id,
                    "actor_id": safe_actor_id,
                    "elapsed_ms": elapsed_ms,
                    "outcome": outcome,
                },
                context={"module": "collectives", "operation": operation},
            )
        except Exception:  # pragma: no cover - defensive guard
            _LOGGER.exception("Failed to emit membership event")


def record_membership_added(
    *,
    collective_id: int,
    member_id: int | None,
    actor_id: int | None,
    elapsed_ms: float,
    outcome: Outcome = "success",
) -> None:
    """Record observability signals for a membership addition."""

    record_membership_operation(
        "added",
        collective_id=collective_id,
        member_id=member_id,
        actor_id=actor_id,
        elapsed_ms=elapsed_ms,
        outcome=outcome,
    )


def record_membership_role_changed(
    *,
    collective_id: int,
    member_id: int | None,
    actor_id: int | None,
    elapsed_ms: float,
    outcome: Outcome = "success",
) -> None:
    """Record observability signals for a membership role change."""

    record_membership_operation(
        "role_changed",
        collective_id=collective_id,
        member_id=member_id,
        actor_id=actor_id,
        elapsed_ms=elapsed_ms,
        outcome=outcome,
    )


def record_membership_removed(
    *,
    collective_id: int,
    member_id: int,
    actor_id: int | None,
    elapsed_ms: float,
    outcome: Outcome = "success",
) -> None:
    """Record observability signals for a membership removal."""

    record_membership_operation(
        "removed",
        collective_id=collective_id,
        member_id=member_id,
        actor_id=actor_id,
        elapsed_ms=elapsed_ms,
        outcome=outcome,
    )
