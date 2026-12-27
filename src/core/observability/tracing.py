"""OpenTelemetry tracing bootstrap utilities and middleware."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from django.http import HttpRequest, HttpResponse
from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.django import DjangoInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    SimpleSpanProcessor,
    SpanExporter,
    SpanExportResult,
    SpanProcessor,
)
from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased
from opentelemetry.trace import Span

from core.configuration import TracingConfig

_LOGGER = logging.getLogger(__name__)


class _SpanProcessorAdapter(SpanProcessor):
    """Defensive wrapper that tolerates partial span processor implementations."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner

    def on_start(self, span: Span, parent_context: Context | None = None) -> None:
        callback = getattr(self._inner, "on_start", None)
        if callback is None:
            return
        try:
            callback(span, parent_context=parent_context)
        except TypeError:
            callback(span)

    def on_end(self, span: ReadableSpan) -> None:
        callback = getattr(self._inner, "on_end", None)
        if callback is None:
            return
        callback(span)

    def shutdown(self) -> None:
        callback = getattr(self._inner, "shutdown", None)
        if callback is None:
            return
        callback()

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        callback = getattr(self._inner, "force_flush", None)
        if callback is None:
            return True
        try:
            result = callback(timeout_millis=timeout_millis)
        except TypeError:
            result = callback()
        return bool(result)


@dataclass(slots=True)
class TracingState:
    """Representation of the active tracing provider and instrumentation."""

    config: TracingConfig
    provider: TracerProvider | None
    instrumentor: DjangoInstrumentor | None
    span_processor: SpanProcessor | None

    @property
    def enabled(self) -> bool:
        return self.provider is not None


_STATE: TracingState | None = None


def _build_provider(config: TracingConfig) -> TracerProvider | None:
    if not config.enabled:
        return None

    current = trace.get_tracer_provider()
    if isinstance(current, TracerProvider):
        return current

    resource_attributes = {
        "service.name": config.service_name,
    }
    if config.environment:
        resource_attributes["deployment.environment"] = config.environment
    if config.service_namespace:
        resource_attributes["service.namespace"] = config.service_namespace

    resource = Resource.create(resource_attributes)
    sampler = ParentBased(TraceIdRatioBased(config.sampler_ratio))
    provider = TracerProvider(resource=resource, sampler=sampler)
    trace.set_tracer_provider(provider)
    return provider


def _build_exporter(config: TracingConfig) -> OTLPSpanExporter:
    kwargs: dict[str, Any] = {
        "endpoint": config.exporter_endpoint,
        "timeout": config.exporter_timeout,
    }
    if config.exporter_headers:
        kwargs["headers"] = config.exporter_headers
    return OTLPSpanExporter(**kwargs)


def init_tracing(config: TracingConfig) -> TracingState:
    """Initialise tracing instrumentation if requested."""

    global _STATE

    # agent-entrypoint: extend exporter configuration and instrumentation toggles here.
    provider = _build_provider(config)
    if provider is None:
        _STATE = TracingState(config=config, provider=None, instrumentor=None, span_processor=None)
        return _STATE

    exporter = None
    span_processor: SpanProcessor | None = None
    if config.exporter_endpoint:
        exporter = _build_exporter(config)
        raw_processor = BatchSpanProcessor(exporter)
        span_processor = _SpanProcessorAdapter(raw_processor)
        provider.add_span_processor(span_processor)
    else:
        null_processor = SimpleSpanProcessor(_NullSpanExporter())
        span_processor = null_processor
        provider.add_span_processor(span_processor)
        _LOGGER.warning(
            "Tracing enabled without exporter endpoint; spans will be recorded but not exported.",
        )

    instrumentor = None
    if config.instrument_django:
        instrumentor = DjangoInstrumentor()
        if not getattr(instrumentor, "_is_instrumented", False):
            instrumentor.instrument()

    _STATE = TracingState(
        config=config,
        provider=provider,
        instrumentor=instrumentor,
        span_processor=span_processor,
    )
    return _STATE


def current_state() -> TracingState:
    global _STATE
    if _STATE is None:
        raise RuntimeError("Tracing has not been initialised")
    return _STATE


def trace_context_middleware(
    get_response: Callable[[HttpRequest], HttpResponse],
) -> Callable[[HttpRequest], HttpResponse]:
    """Add contextual information to active spans to enrich telemetry."""

    # agent-safe-task: add new span attributes or context enrichments inside this closure.
    def middleware(request: HttpRequest) -> HttpResponse:
        state = current_state()
        if not state.enabled:
            return get_response(request)

        span = trace.get_current_span()
        if span and span.is_recording():
            match = getattr(request, "resolver_match", None)
            if match:
                if match.view_name:
                    span.update_name(match.view_name)
                elif match.route:
                    span.update_name(match.route)
            span.set_attribute("http.method", request.method)
            span.set_attribute("http.target", request.get_full_path())

        response = get_response(request)

        if span and span.is_recording():
            span.set_attribute("http.status_code", getattr(response, "status_code", 200))
        return response

    return middleware


def shutdown_tracing() -> None:
    state = current_state()
    if not state.enabled:
        return
    assert state.provider is not None
    if state.span_processor is not None:
        state.span_processor.shutdown()
        aggregator = getattr(state.provider, "_active_span_processor", None)
        if aggregator is not None and hasattr(aggregator, "_span_processors"):
            lock: Any = getattr(aggregator, "_lock", None)

            def _prune() -> None:
                processors = tuple(
                    sp
                    for sp in getattr(aggregator, "_span_processors", ())
                    if sp is not state.span_processor
                )
                aggregator._span_processors = processors

            if hasattr(lock, "__enter__"):
                with lock:
                    _prune()
            else:
                _prune()
    if state.instrumentor is not None and getattr(state.instrumentor, "_is_instrumented", False):
        state.instrumentor.uninstrument()
    global _STATE
    _STATE = TracingState(
        config=state.config,
        provider=None,
        instrumentor=None,
        span_processor=None,
    )


class _NullSpanExporter(SpanExporter):
    """Drop spans while keeping them recording for middleware enrichment."""

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        return None

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True
