from __future__ import annotations

import types

import pytest

from core.configuration import MetricsConfig, TracingConfig
from core.extensions.telemetry import (
    bind_extension_context,
    extension_span,
    measure_bootstrap,
    observe_extension_result,
)
from core.observability.metrics import init_metrics
from core.observability.tracing import init_tracing, shutdown_tracing


@pytest.fixture(name="metrics_config")
def metrics_config_fixture() -> MetricsConfig:
    return MetricsConfig(
        enabled=True,
        service_name="yayay",
        default_labels={"env": "test"},
        endpoint_enabled=True,
        endpoint_path="/observability/metrics/",
        endpoint_auth_token=None,
        multiprocess_mode="disabled",
        multiprocess_directory=None,
        include_runtime_metrics=False,
        request_duration_buckets=(0.1, 0.5, 1.0),
    )


@pytest.fixture(autouse=True)
def reset_metrics_state():
    yield
    init_metrics(
        MetricsConfig(
            enabled=False,
            service_name="yayay",
            default_labels={},
            endpoint_enabled=False,
            endpoint_path="/observability/metrics/",
            endpoint_auth_token=None,
            multiprocess_mode="disabled",
            multiprocess_directory=None,
            include_runtime_metrics=False,
            request_duration_buckets=(0.1, 0.5, 1.0),
        )
    )


@pytest.fixture
def tracing_state():
    state = init_tracing(
        TracingConfig(
            enabled=True,
            service_name="yayay",
            service_namespace="platform",
            environment="test",
            exporter_endpoint=None,
            exporter_timeout=1.0,
            exporter_headers={},
            instrument_django=False,
            sampler_ratio=1.0,
        )
    )
    try:
        yield state
    finally:
        try:
            shutdown_tracing()
        except RuntimeError:
            pass


class _DummySpan:
    def __init__(self, name: str) -> None:
        self.name = name
        self.attributes: dict[str, object] = {}
        self.statuses: list[object] = []
        self.exceptions: list[BaseException] = []

    def set_attribute(self, key: str, value: object) -> None:
        self.attributes[key] = value

    def set_status(self, status: object) -> None:
        self.statuses.append(status)

    def record_exception(self, exc: BaseException) -> None:
        self.exceptions.append(exc)

    def __enter__(self) -> _DummySpan:
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False


class _DummyTracer:
    def __init__(self) -> None:
        self.spans: list[_DummySpan] = []

    def start_as_current_span(self, name: str) -> _DummySpan:
        span = _DummySpan(name)
        self.spans.append(span)
        return span


def test_observe_extension_result_records_metrics(metrics_config):
    state = init_metrics(metrics_config)
    observe_extension_result(
        state,
        extension_key="demo",
        outcome="success",
        duration_seconds=0.2,
    )
    registry = state.registry
    assert registry is not None
    total_value = registry.get_sample_value(
        "yayay_extension_load_total",
        labels={"extension": "demo", "outcome": "success", "env": "test"},
    )
    assert total_value == pytest.approx(1.0)
    duration_sum = registry.get_sample_value(
        "yayay_extension_load_duration_seconds_sum",
        labels={"extension": "demo", "outcome": "success", "env": "test"},
    )
    assert duration_sum is not None and duration_sum >= 0.0


def test_observe_extension_result_ignores_disabled_registry():
    state = init_metrics(
        MetricsConfig(
            enabled=False,
            service_name="yayay",
            default_labels={},
            endpoint_enabled=False,
            endpoint_path="/observability/metrics/",
            endpoint_auth_token=None,
            multiprocess_mode="disabled",
            multiprocess_directory=None,
            include_runtime_metrics=False,
            request_duration_buckets=(0.1, 0.5, 1.0),
        )
    )
    observe_extension_result(state, extension_key="demo", outcome="failure", duration_seconds=0.0)
    # Should not raise and must leave registry unset
    assert state.registry is None


def test_extension_span_records_attributes_and_status(monkeypatch, tracing_state):
    tracer = _DummyTracer()
    monkeypatch.setattr("core.extensions.telemetry.trace.get_tracer", lambda _: tracer)

    with extension_span(
        tracing_state,
        extension_key="demo",
        import_path="pkg.module.Extension",
    ):
        pass

    assert tracer.spans
    span = tracer.spans[0]
    assert span.name == "extension.bootstrap"
    assert span.attributes["extension.key"] == "demo"
    assert span.attributes["extension.import_path"] == "pkg.module.Extension"
    assert span.statuses and span.statuses[-1].status_code.name == "OK"


def test_extension_span_records_failure(monkeypatch, tracing_state):
    tracer = _DummyTracer()
    monkeypatch.setattr("core.extensions.telemetry.trace.get_tracer", lambda _: tracer)

    with pytest.raises(RuntimeError):
        with extension_span(
            tracing_state,
            extension_key="demo",
            import_path="pkg.module.Extension",
        ):
            raise RuntimeError("boom")

    span = tracer.spans[0]
    assert span.exceptions and isinstance(span.exceptions[-1], RuntimeError)
    assert span.statuses and span.statuses[-1].status_code.name == "ERROR"


def test_bind_extension_context_is_noop_when_events_missing():
    with bind_extension_context(None, extension_key="demo", import_path="pkg.Extension"):
        pass


def test_bind_extension_context_binds_and_restores(monkeypatch):
    calls: list[tuple[str, dict[str, str]]] = []

    class _DummyBinding:
        def __init__(self, ctx):
            self.ctx = ctx

        def __enter__(self):
            calls.append(("enter", self.ctx))

        def __exit__(self, exc_type, exc, tb):
            calls.append(("exit", self.ctx))

    class _DummyEvents:
        def bind_context(self, **kwargs):
            calls.append(("bind", kwargs))
            return _DummyBinding(kwargs)

    events = _DummyEvents()

    with bind_extension_context(events, extension_key="demo", import_path="pkg.Extension"):
        calls.append(("body", {}))

    assert calls[0] == ("bind", {"extension": "demo", "extension_import": "pkg.Extension"})
    assert calls[-1] == ("exit", {"extension": "demo", "extension_import": "pkg.Extension"})


def test_measure_bootstrap_reports_elapsed(monkeypatch):
    counter = types.SimpleNamespace(value=0)

    def _fake_perf_counter():
        counter.value += 0.25
        return counter.value

    monkeypatch.setattr("core.extensions.telemetry.time.perf_counter", _fake_perf_counter)

    elapsed = measure_bootstrap()
    assert elapsed() == pytest.approx(0.25)
