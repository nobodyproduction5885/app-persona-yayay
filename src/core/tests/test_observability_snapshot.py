import json
from io import StringIO

import pytest
from django.core.management import call_command

from core.configuration import MetricsConfig, ProjectSettings, TracingConfig
from core.extensions import bootstrap_extensions, clear_registry
from core.observability import init_event_emitter, set_event_emitter
from core.observability.metrics import init_metrics
from core.observability.snapshot import collect_snapshot
from core.observability.tracing import init_tracing, shutdown_tracing


@pytest.fixture(autouse=True)
def _cleanup_observability():
    from django.conf import settings

    clear_registry()
    set_event_emitter(None)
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
            request_duration_buckets=(0.25, 0.5, 1.0),
        )
    )
    try:
        shutdown_tracing()
    except RuntimeError:
        pass
    for attr in ("METRICS_STATE", "TRACING_STATE"):
        if hasattr(settings, attr):
            delattr(settings, attr)
    yield
    from django.conf import settings

    clear_registry()
    set_event_emitter(None)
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
            request_duration_buckets=(0.25, 0.5, 1.0),
        )
    )
    try:
        shutdown_tracing()
    except RuntimeError:
        pass
    for attr in ("METRICS_STATE", "TRACING_STATE"):
        if hasattr(settings, attr):
            delattr(settings, attr)


def _metrics_config() -> MetricsConfig:
    return MetricsConfig(
        enabled=True,
        service_name="yayay",
        default_labels={"environment": "test"},
        endpoint_enabled=True,
        endpoint_path="/observability/metrics/",
        endpoint_auth_token=None,
        multiprocess_mode="disabled",
        multiprocess_directory=None,
        include_runtime_metrics=False,
        request_duration_buckets=(0.25, 0.5, 1.0),
    )


def _tracing_config() -> TracingConfig:
    return TracingConfig(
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


def test_collect_snapshot_includes_extension_metadata() -> None:
    metrics_state = init_metrics(_metrics_config())
    tracing_state = init_tracing(_tracing_config())
    emitter = init_event_emitter(metrics_state, tracing_state)

    settings = ProjectSettings(
        extensions=["core.extensions.sample.SampleTelemetryExtension"],
        extensions_autodiscover=False,
    )

    handles = bootstrap_extensions(settings, metrics_state, tracing_state, emitter)

    snapshot = collect_snapshot(
        metrics_state=metrics_state,
        tracing_state=tracing_state,
        extensions=handles,
        health_payload={"status": "ok", "components": {}, "metadata": {}, "timestamp": "now"},
    )
    payload = snapshot.to_dict()

    assert payload["metrics"]["enabled"] is True
    assert payload["metrics"]["service_name"] == "yayay"
    assert payload["tracing"]["enabled"] is True
    assert payload["tracing"]["environment"] == "test"
    assert payload["health"]["status"] == "ok"
    assert payload["service"]["name"] == "yayay"
    assert payload["extensions"]
    assert payload["extensions"][0]["key"] == "sample.telemetry"


def test_collect_snapshot_defaults_when_states_missing() -> None:
    snapshot = collect_snapshot(
        metrics_state=None,
        tracing_state=None,
        extensions=(),
        health_payload={"status": "degraded", "components": {}},
    )
    payload = snapshot.to_dict()

    assert payload["metrics"] == {"enabled": False}
    assert payload["tracing"] == {"enabled": False}
    assert payload["extensions"] == []
    assert payload["health"]["status"] == "degraded"


def test_observability_snapshot_command(monkeypatch) -> None:
    payload = {
        "generated_at": "now",
        "service": {"name": "yayay"},
        "environment": {},
        "metrics": {"enabled": False},
        "tracing": {"enabled": False},
        "health": {"status": "ok"},
        "extensions": [],
    }

    monkeypatch.setattr(
        "core.management.commands.observability_snapshot.collect_snapshot",
        lambda: type("S", (), {"to_dict": lambda self: payload})(),
    )

    buffer = StringIO()
    call_command("observability_snapshot", stdout=buffer)
    output = json.loads(buffer.getvalue())
    assert output == payload

