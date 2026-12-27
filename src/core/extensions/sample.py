"""Reference extension demonstrating instrumentation hooks."""

from __future__ import annotations

import logging

from opentelemetry import trace
from prometheus_client import Gauge

from .base import BaseExtension, ExtensionContext

_LOGGER = logging.getLogger(__name__)


class SampleTelemetryExtension(BaseExtension):
    """Simple extension that records telemetry when it loads."""

    key = "sample.telemetry"
    name = "Sample Telemetry Extension"
    version = "1.0.0"
    description = "Demonstrates how extensions can emit metrics and tracing spans."

    def setup(self, context: ExtensionContext) -> None:
        _LOGGER.info("Bootstrapping extension", extra={"extension": self.key})

        if context.metrics.enabled:
            kwargs = context.metrics.metric_kwargs()
            default_label_names: tuple[str, ...] = ()
            if context.metrics.default_labels:
                default_label_names = tuple(context.metrics.default_labels.keys())
            gauge = Gauge(
                "extension_bootstrap_total",
                "Count of extension bootstrap executions.",
                labelnames=("extension", *default_label_names),
                **kwargs,
            )
            gauge.labels(**context.metrics.labels_with_defaults(extension=self.key)).inc()

        if context.tracing.enabled:
            tracer = trace.get_tracer(__name__)
            with tracer.start_as_current_span("extension.bootstrap") as span:
                span.set_attribute("extension.key", self.key)
                span.set_attribute("extension.name", self.name)

        context.events.emit(
            "extension.bootstrap",
            severity="info",
            payload={"extension": self.key, "name": self.name},
        )
