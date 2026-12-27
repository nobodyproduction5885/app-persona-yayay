"""Reference extension illustrating observability best practices."""

from __future__ import annotations

from prometheus_client import Counter, Gauge
from opentelemetry import trace

from core.extensions.base import BaseExtension, ExtensionContext


class ReferenceObservabilityExtension(BaseExtension):
    """Demonstration extension emitting metrics, traces, and structured events."""

    key = "reference.observability"
    name = "Observability Reference Extension"
    version = "1.0.0"
    description = "Emits sample metrics, spans, and events to validate extension contracts."

    def __init__(self) -> None:
        self._gauge: Gauge | None = None
        self._counter: Counter | None = None

    def setup(self, context: ExtensionContext) -> None:
        if context.metrics.enabled:
            if self._gauge is None:
                self._gauge = Gauge(
                    "extension_reference_ready",
                    "Indicates the reference extension initialised successfully.",
                    labelnames=("extension",),
                    **context.metrics.metric_kwargs(),
                )
            self._gauge.labels(self.key).set(1)

            if self._counter is None:
                self._counter = Counter(
                    "extension_reference_bootstrap_total",
                    "Number of times the reference extension initialised.",
                    labelnames=("extension",),
                    **context.metrics.metric_kwargs(),
                )
            self._counter.labels(self.key).inc()

        if context.tracing.enabled:
            tracer = trace.get_tracer(__name__)
            with tracer.start_as_current_span("extension.reference.bootstrap") as span:
                span.set_attribute("extension.key", self.key)
                span.set_attribute("extension.name", self.name)

        context.events.emit(
            "extension.reference.bootstrap",
            severity="info",
            payload={"extension": self.key, "version": self.version},
        )

    def teardown(self) -> None:
        if self._gauge is not None:
            if hasattr(self._gauge, "clear"):
                self._gauge.clear()
            self._gauge = None
        if self._counter is not None:
            if hasattr(self._counter, "clear"):
                self._counter.clear()
            self._counter = None

