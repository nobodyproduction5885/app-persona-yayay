"""Observability helpers centralising logging and request correlation."""

from .events import (
    EventEmitter,
    ObservabilityEvent,
    current_emitter,
    emit_health_event,
    init_event_emitter,
    install_logging_sink,
    install_metrics_sink,
    install_tracing_sink,
    set_event_emitter,
)
from .logging import (
    JsonFormatter,
    RequestIdFilter,
    TraceContextFilter,
    bind_request_id,
    build_logging_config,
    clear_request_id,
    current_request_id,
)
from .metrics import MetricsState, init_metrics, metrics_middleware, render_prometheus_metrics
from .tracing import TracingState, init_tracing, shutdown_tracing, trace_context_middleware

__all__ = [
    "EventEmitter",
    "ObservabilityEvent",
    "RequestIdFilter",
    "TraceContextFilter",
    "bind_request_id",
    "build_logging_config",
    "clear_request_id",
    "current_request_id",
    "current_emitter",
    "emit_health_event",
    "MetricsState",
    "init_metrics",
    "init_event_emitter",
    "install_logging_sink",
    "install_metrics_sink",
    "install_tracing_sink",
    "metrics_middleware",
    "render_prometheus_metrics",
    "set_event_emitter",
    "TracingState",
    "init_tracing",
    "shutdown_tracing",
    "trace_context_middleware",
]
