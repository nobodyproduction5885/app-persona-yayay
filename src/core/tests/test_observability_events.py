from __future__ import annotations

from collections.abc import Iterator, Mapping

import pytest

from core.configuration import MetricsConfig, TracingConfig
from core.observability import (
    EventEmitter,
    ObservabilityEvent,
    emit_health_event,
    init_event_emitter,
    set_event_emitter,
)
from core.observability.events import install_logging_sink, install_tracing_sink
from core.observability.metrics import init_metrics
from core.observability.tracing import init_tracing, shutdown_tracing


def _metrics_config() -> MetricsConfig:
    return MetricsConfig(
        enabled=True,
        service_name="yayay",
        default_labels={},
        endpoint_enabled=False,
        endpoint_path="/observability/metrics/",
        endpoint_auth_token=None,
        multiprocess_mode="disabled",
        multiprocess_directory=None,
        include_runtime_metrics=False,
        request_duration_buckets=(0.25, 0.5, 1.0),
    )


def _tracing_config() -> TracingConfig:
    return TracingConfig(
        enabled=False,
        service_name="yayay",
        service_namespace=None,
        environment="test",
        exporter_endpoint=None,
        exporter_timeout=1.0,
        exporter_headers={},
        instrument_django=False,
        sampler_ratio=1.0,
    )


@pytest.fixture(autouse=True)
def _cleanup_event_emitter() -> Iterator[None]:
    yield
    set_event_emitter(None)
    try:
        shutdown_tracing()
    except RuntimeError:
        pass


def test_event_emitter_context_binding_and_logging() -> None:
    emitter = EventEmitter()
    events: list[str] = []

    def _sink(event) -> None:
        events.append(event.name)
        assert event.context["request_id"] == "abc-123"
        assert event.payload["value"] == 42

    emitter.register_sink(_sink)
    install_logging_sink(emitter)

    with emitter.bind_context(request_id="abc-123"):
        emitter.emit("demo.event", payload={"value": 42})

    assert events == ["demo.event"]


def test_metrics_sink_records_health_report() -> None:
    metrics_state = init_metrics(_metrics_config())
    tracing_state = init_tracing(_tracing_config())
    emitter = init_event_emitter(metrics_state, tracing_state)

    emit_health_event(
        {
            "status": "degraded",
            "components": {
                "celery": {"status": "degraded", "latency_ms": 12.0},
                "database": {"status": "ok", "latency_ms": 4.0},
            },
        },
        emitter=emitter,
    )

    registry = metrics_state.registry
    assert registry is not None

    counter = registry.get_sample_value(
        "yayay_observability_events_total",
        labels={"event": "health.report", "severity": "warning"},
    )
    assert counter == pytest.approx(1.0)

    overall = registry.get_sample_value("yayay_health_overall_status")
    assert overall == pytest.approx(0.5)

    celery_value = registry.get_sample_value(
        "yayay_health_component_status",
        labels={"component": "celery"},
    )
    assert celery_value == pytest.approx(0.5)

    latency_sum = registry.get_sample_value(
        "yayay_health_probe_duration_seconds_sum",
        labels={"component": "celery"},
    )
    assert latency_sum == pytest.approx(0.012, rel=1e-3)


def test_tracing_sink_appends_event(monkeypatch: pytest.MonkeyPatch) -> None:
    metrics_state = init_metrics(_metrics_config())
    tracing_state = init_tracing(
        TracingConfig(
            enabled=True,
            service_name="yayay",
            service_namespace=None,
            environment="test",
            exporter_endpoint=None,
            exporter_timeout=1.0,
            exporter_headers={},
            instrument_django=False,
            sampler_ratio=1.0,
        )
    )
    emitter = EventEmitter()
    install_tracing_sink(emitter)

    recorded: list[Mapping[str, Mapping[str, object]]] = []

    class _Span:
        def is_recording(self) -> bool:
            return True

        def add_event(self, name: str, attributes: Mapping[str, object]) -> None:
            recorded.append({name: attributes})

    monkeypatch.setattr("core.observability.events.trace.get_current_span", lambda: _Span())

    emitter.emit("custom.event", severity="warning", payload={"value": 1})

    assert recorded
    event = recorded[0]
    assert "custom.event" in event
    assert event["custom.event"]["event.severity"] == "warning"
    assert event["custom.event"]["payload.value"] == 1


def test_unregister_sink_is_idempotent() -> None:
    emitter = EventEmitter()
    values: list[int] = []

    def _sink(event: ObservabilityEvent) -> None:
        values.append(1)

    emitter.register_sink(_sink)
    emitter.emit("first")
    assert values == [1]

    emitter.unregister_sink(_sink)
    emitter.unregister_sink(_sink)  # second call should be a no-op
    emitter.emit("second")
    assert values == [1]


def test_emit_merges_explicit_context() -> None:
    emitter = EventEmitter()
    contexts: list[Mapping[str, object]] = []

    def _sink(event: ObservabilityEvent) -> None:
        contexts.append(event.context)

    emitter.register_sink(_sink)

    with emitter.bind_context(request_id="abc-123"):
        emitter.emit("demo", context={"user": "u-1"})

    assert contexts == [{"request_id": "abc-123", "user": "u-1"}]
