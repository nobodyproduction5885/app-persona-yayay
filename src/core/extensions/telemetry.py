"""Telemetry helpers for extension bootstrap instrumentation."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from threading import RLock
from typing import Literal

from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode
from prometheus_client import Counter, Histogram

from core.observability.metrics import MetricsState
from core.observability.tracing import TracingState

Outcome = Literal["success", "failure"]


@dataclass(slots=True)
class _MetricsHandles:
    """Cached Prometheus collectors for extension bootstrap telemetry."""

    load_total: Counter
    load_failures: Counter
    load_duration: Histogram


_HANDLES: _MetricsHandles | None = None
_HANDLES_LOCK = RLock()
_HANDLES_STATE: MetricsState | None = None


def _build_handles(metrics_state: MetricsState) -> _MetricsHandles:
    kwargs = metrics_state.metric_kwargs()
    default_labels = tuple((metrics_state.default_labels or {}).keys())

    load_total = Counter(
        "extension_load_total",
        "Count of extension bootstrap attempts by outcome.",
        labelnames=("extension", "outcome", *default_labels),
        **kwargs,
    )
    load_failures = Counter(
        "extension_load_failures_total",
        "Count of extension bootstrap failures.",
        labelnames=("extension", *default_labels),
        **kwargs,
    )
    load_duration = Histogram(
        "extension_load_duration_seconds",
        "Duration of extension bootstrap operations in seconds.",
        labelnames=("extension", "outcome", *default_labels),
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
    return _MetricsHandles(
        load_total=load_total,
        load_failures=load_failures,
        load_duration=load_duration,
    )


def _ensure_handles(metrics_state: MetricsState) -> _MetricsHandles:
    global _HANDLES, _HANDLES_STATE
    with _HANDLES_LOCK:
        if _HANDLES is not None and _HANDLES_STATE is metrics_state:
            return _HANDLES
        if not metrics_state.enabled:
            raise RuntimeError("Metrics registry is disabled")
        handles = _build_handles(metrics_state)
        _HANDLES = handles
        _HANDLES_STATE = metrics_state
        return handles


def observe_extension_result(
    metrics_state: MetricsState,
    *,
    extension_key: str,
    outcome: Outcome,
    duration_seconds: float,
) -> None:
    """Record metrics for an extension bootstrap outcome."""

    if not metrics_state.enabled:
        return
    handles = _ensure_handles(metrics_state)
    labels = metrics_state.labels_with_defaults(extension=extension_key, outcome=outcome)
    handles.load_total.labels(**labels).inc()
    handles.load_duration.labels(**labels).observe(duration_seconds)
    if outcome == "failure":
        failure_labels = metrics_state.labels_with_defaults(extension=extension_key)
        handles.load_failures.labels(**failure_labels).inc()


@contextmanager
def extension_span(
    tracing_state: TracingState,
    *,
    extension_key: str,
    import_path: str,
) -> Iterator[None]:
    """Create an OpenTelemetry span around extension bootstrap if tracing is on."""

    if not tracing_state.enabled:
        yield
        return

    tracer = trace.get_tracer("core.extensions")
    with tracer.start_as_current_span("extension.bootstrap") as span:
        span.set_attribute("extension.key", extension_key)
        span.set_attribute("extension.import_path", import_path)
        try:
            yield
            span.set_status(Status(StatusCode.OK))
        except Exception as exc:
            span.record_exception(exc)
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            raise


@contextmanager
def bind_extension_context(events, *, extension_key: str, import_path: str) -> Iterator[None]:
    """Bind common event context for the duration of an extension bootstrap."""

    if events is None:
        yield
        return
    binding = events.bind_context(extension=extension_key, extension_import=import_path)
    with binding:
        yield


def measure_bootstrap() -> Callable[[], float]:
    """Return a callable computing elapsed duration in seconds."""

    start = time.perf_counter()

    def _elapsed() -> float:
        return max(time.perf_counter() - start, 0.0)

    return _elapsed


__all__ = [
    "Outcome",
    "observe_extension_result",
    "extension_span",
    "bind_extension_context",
    "measure_bootstrap",
]
