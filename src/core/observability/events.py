"""Observability event bus wiring metrics, tracing, and structured logging."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from threading import RLock
from typing import Any

from prometheus_client import Counter, Gauge, Histogram
from opentelemetry import trace

from .metrics import MetricsState
from .tracing import TracingState

Severity = str
EventSink = Callable[["ObservabilityEvent"], None]

_logger = logging.getLogger(__name__)


@dataclass(slots=True)
class ObservabilityEvent:
    """Representation of a structured telemetry event."""

    name: str
    timestamp: datetime
    severity: Severity
    payload: Mapping[str, Any]
    context: Mapping[str, Any]


class EventEmitter:
    """Thread-safe event bus that dispatches events to registered sinks."""

    def __init__(self) -> None:
        self._sinks: list[EventSink] = []
        self._lock = RLock()
        self._context: ContextVar[dict[str, Any] | None] = ContextVar(
            "core_observability_event_context",
            default=None,
        )

    def register_sink(self, sink: EventSink) -> None:
        """Register a sink to receive all emitted events."""

        with self._lock:
            if sink in self._sinks:
                return
            self._sinks.append(sink)

    def unregister_sink(self, sink: EventSink) -> None:
        """Remove a previously registered sink."""

        with self._lock:
            try:
                self._sinks.remove(sink)
            except ValueError:
                return

    def emit(
        self,
        name: str,
        *,
        severity: Severity = "info",
        payload: Mapping[str, Any] | None = None,
        context: Mapping[str, Any] | None = None,
        timestamp: datetime | None = None,
    ) -> ObservabilityEvent:
        """Emit an event and dispatch it to registered sinks."""

        event_context: dict[str, Any] = {}
        bound = self._context.get()
        if bound:
            event_context.update(bound)
        if context:
            event_context.update(context)

        event = ObservabilityEvent(
            name=name,
            timestamp=timestamp or datetime.now(UTC),
            severity=severity,
            payload=dict(payload or {}),
            context=event_context,
        )

        with self._lock:
            sinks = tuple(self._sinks)
        for sink in sinks:
            try:
                sink(event)
            except Exception:  # pragma: no cover - sinks must not break dispatch
                _logger.exception("Observability event sink failed", extra={"event": name})
        return event

    def bind_context(self, **values: Any) -> AbstractContextManager[None]:
        """Temporarily bind contextual values applied to subsequent events."""

        return _ContextBinding(self._context, values)

    def clear_sinks(self) -> None:
        """Remove all registered sinks (testing helper)."""

        with self._lock:
            self._sinks.clear()


class _ContextBinding(AbstractContextManager[None]):
    def __init__(
        self, context_var: ContextVar[dict[str, Any] | None], values: Mapping[str, Any]
    ) -> None:
        self._context_var = context_var
        self._values = dict(values)
        self._token: Any | None = None

    def __enter__(self) -> None:
        current = self._context_var.get()
        original: dict[str, Any] = dict(current or {})
        original.update(self._values)
        self._token = self._context_var.set(original)

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._token is not None:
            self._context_var.reset(self._token)
            self._token = None


_EVENT_LOCK = RLock()
_EVENT_EMITTER: EventEmitter | None = None


def current_emitter() -> EventEmitter:
    """Return the globally configured event emitter."""

    with _EVENT_LOCK:
        if _EVENT_EMITTER is None:
            raise RuntimeError("Observability event emitter has not been initialised")
        return _EVENT_EMITTER


def init_event_emitter(
    metrics_state: MetricsState,
    tracing_state: TracingState,
) -> EventEmitter:
    """Initialise the global event emitter and install default sinks."""

    emitter = EventEmitter()
    install_logging_sink(emitter)

    if metrics_state.enabled:
        install_metrics_sink(emitter, metrics_state)
    if tracing_state.enabled:
        install_tracing_sink(emitter)

    with _EVENT_LOCK:
        global _EVENT_EMITTER
        _EVENT_EMITTER = emitter
    return emitter


def set_event_emitter(emitter: EventEmitter | None) -> None:
    """Override the global emitter (intended for tests)."""

    with _EVENT_LOCK:
        global _EVENT_EMITTER
        _EVENT_EMITTER = emitter


def install_logging_sink(emitter: EventEmitter) -> None:
    """Register the structured logging sink."""

    logger = logging.getLogger("core.observability.events")
    level_map = {
        "debug": logging.DEBUG,
        "info": logging.INFO,
        "warning": logging.WARNING,
        "error": logging.ERROR,
        "critical": logging.CRITICAL,
    }

    def _sink(event: ObservabilityEvent) -> None:
        level = level_map.get(event.severity, logging.INFO)
        logger.log(
            level,
            "observability event %s",
            event.name,
            extra={
                "event_name": event.name,
                "event_severity": event.severity,
                "event_context": event.context,
                "event_payload": event.payload,
            },
        )

    emitter.register_sink(_sink)


def install_tracing_sink(emitter: EventEmitter) -> None:
    """Register a sink that appends events to the current span when recording."""

    def _sink(event: ObservabilityEvent) -> None:
        span = trace.get_current_span()
        if not span or not span.is_recording():
            return
        attributes: dict[str, Any] = {
            "event.severity": event.severity,
        }
        if event.context:
            for key, value in event.context.items():
                attributes[f"context.{key}"] = value
        for key, value in event.payload.items():
            attributes[f"payload.{key}"] = value
        span.add_event(event.name, attributes=attributes)

    emitter.register_sink(_sink)


_HEALTH_STATUS = {"ok": 1.0, "degraded": 0.5, "error": 0.0}


def install_metrics_sink(emitter: EventEmitter, metrics_state: MetricsState) -> None:
    """Register metrics collectors for event counting and health snapshots."""

    kwargs = metrics_state.metric_kwargs()
    default_labels = tuple((metrics_state.default_labels or {}).keys())

    event_counter = Counter(
        "observability_events_total",
        "Count of observability events emitted.",
        labelnames=("event", "severity", *default_labels),
        **kwargs,
    )
    health_status = Gauge(
        "health_component_status",
        "Latest component health status (1=ok, 0.5=degraded, 0=error).",
        labelnames=("component", *default_labels),
        **kwargs,
    )
    health_overall = Gauge(
        "health_overall_status",
        "Latest overall health status (1=ok, 0.5=degraded, 0=error).",
        labelnames=default_labels,
        **kwargs,
    )
    health_latency = Histogram(
        "health_probe_duration_seconds",
        "Latency distribution for health probes.",
        labelnames=("component", *default_labels),
        buckets=(
            0.001,
            0.005,
            0.01,
            0.025,
            0.05,
            0.1,
            0.25,
            0.5,
            1.0,
            2.5,
        ),
        **kwargs,
    )

    def _sink(event: ObservabilityEvent) -> None:
        labels = metrics_state.labels_with_defaults(event=event.name, severity=event.severity)
        event_counter.labels(**labels).inc()

        if event.name != "health.report":
            return

        payload = event.payload
        overall = payload.get("status")
        if isinstance(overall, str):
            overall_value = _HEALTH_STATUS.get(overall, 0.0)
            if default_labels:
                health_overall.labels(**metrics_state.labels_with_defaults()).set(overall_value)
            else:
                health_overall.set(overall_value)

        components = payload.get("components")
        if isinstance(components, Mapping):
            for name, info in components.items():
                if not isinstance(info, Mapping):
                    continue
                status = info.get("status")
                value = _HEALTH_STATUS.get(str(status), 0.0)
                health_status.labels(**metrics_state.labels_with_defaults(component=str(name))).set(
                    value
                )
                latency = info.get("latency_ms")
                if isinstance(latency, int | float):
                    health_latency.labels(
                        **metrics_state.labels_with_defaults(component=str(name))
                    ).observe(float(latency) / 1000)

    emitter.register_sink(_sink)


def emit_health_event(report: Any, emitter: EventEmitter | None = None) -> None:
    """Publish a health report via the global emitter."""

    target = emitter
    if target is None:
        try:
            target = current_emitter()
        except RuntimeError:
            return
    if target is None:
        return

    raw_payload: Mapping[str, Any]
    if hasattr(report, "to_dict"):
        raw_payload = report.to_dict()
    elif isinstance(report, Mapping):
        raw_payload = report
    else:
        raw_payload = {}

    payload = dict(raw_payload)
    status = str(payload.get("status", "info")).lower()
    severity = {
        "ok": "info",
        "degraded": "warning",
        "error": "error",
    }.get(status, "info")

    target.emit("health.report", severity=severity, payload=payload)
