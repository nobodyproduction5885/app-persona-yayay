from __future__ import annotations

import json
import sys
from types import ModuleType
from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command

from core.configuration import MetricsConfig, ProjectSettings, TracingConfig
from core.extensions import (
    ExtensionHandle,
    bootstrap_extensions,
    clear_entry_point_cache,
    clear_registry,
    get_extension_handles,
    get_extensions,
    register_extension,
)
from core.extensions.base import BaseExtension, ExtensionContext
from core.extensions.discovery import manifest_from_import_path
from core.extensions.reference import ReferenceObservabilityExtension
from core.extensions.reference_contract import ReferenceContractExtension
from core.observability import init_event_emitter, set_event_emitter
from core.observability.metrics import init_metrics
from core.observability.tracing import init_tracing, shutdown_tracing


class FakeDistribution:
    def __init__(self, name: str, version: str, summary: str = "", homepage: str | None = None):
        metadata = {"Name": name}
        if summary:
            metadata["Summary"] = summary
        if homepage:
            metadata["Home-page"] = homepage
        self.metadata = metadata
        self.version = version


class FakeEntryPoint:
    def __init__(
        self, name: str, module: str, attr: str | None = None, dist: FakeDistribution | None = None
    ):
        self.name = name
        self.module = module
        self.attr = attr
        self.group = "yayay.extensions"
        self.dist = dist


class FailingExtension(BaseExtension):
    key = "test.failure"
    name = "Failing Extension"

    def setup(self, context: ExtensionContext) -> None:  # pragma: no cover - executed in tests
        raise RuntimeError("boom")


@pytest.fixture(autouse=True)
def reset_registry():
    yield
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
    clear_entry_point_cache()


def _metrics_config() -> MetricsConfig:
    return MetricsConfig(
        enabled=True,
        service_name="yayay",
        default_labels={},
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


def test_bootstrap_extensions_registers_sample_extension():
    metrics_state = init_metrics(_metrics_config())
    tracing_state = init_tracing(_tracing_config())
    emitter = init_event_emitter(metrics_state, tracing_state)
    captured_events: list[str] = []

    def _capture(event):
        captured_events.append(event.name)

    emitter.register_sink(_capture)
    settings = ProjectSettings(
        extensions=["core.extensions.sample.SampleTelemetryExtension"],
        extensions_autodiscover=False,
    )

    handles = bootstrap_extensions(settings, metrics_state, tracing_state, emitter)

    assert handles and isinstance(handles[0], ExtensionHandle)
    assert handles[0].key == "sample.telemetry"
    assert handles[0].manifest.import_path == ("core.extensions.sample.SampleTelemetryExtension")

    registered = get_extensions()
    assert registered and registered[0].key == "sample.telemetry"
    assert get_extension_handles() == handles

    assert metrics_state.registry is not None
    value = metrics_state.registry.get_sample_value(
        "yayay_extension_bootstrap_total",
        labels={"extension": "sample.telemetry"},
    )
    assert value == pytest.approx(1.0)

    load_total = metrics_state.registry.get_sample_value(
        "yayay_extension_load_total",
        labels={"extension": "sample.telemetry", "outcome": "success"},
    )
    assert load_total == pytest.approx(1.0)

    duration_sum = metrics_state.registry.get_sample_value(
        "yayay_extension_load_duration_seconds_sum",
        labels={"extension": "sample.telemetry", "outcome": "success"},
    )
    assert duration_sum is not None
    assert duration_sum >= 0.0

    assert captured_events.count("extension.load.start") == 1
    assert captured_events.count("extension.load.success") == 1


def test_list_extensions_command_outputs_registered_extensions(capsys):
    metrics_state = init_metrics(_metrics_config())
    tracing_state = init_tracing(_tracing_config())
    emitter = init_event_emitter(metrics_state, tracing_state)
    settings = ProjectSettings(
        extensions=["core.extensions.sample.SampleTelemetryExtension"],
        extensions_autodiscover=False,
    )
    bootstrap_extensions(settings, metrics_state, tracing_state, emitter)

    buffer = StringIO()
    call_command("list_extensions", stdout=buffer)
    output = buffer.getvalue()

    assert "sample.telemetry" in output
    assert "Sample Telemetry Extension" in output
    assert "[settings]" in output
    assert "import: core.extensions.sample.SampleTelemetryExtension" in output


def test_manifest_merge_prefers_entry_point_metadata(monkeypatch):
    distribution = FakeDistribution(
        name="pkg",
        version="1.2.3",
        summary="Demo",
        homepage="https://example",
    )
    monkeypatch.setattr(
        "importlib.metadata.entry_points",
        lambda: [
            FakeEntryPoint(
                "telemetry",
                "core.extensions.sample",
                "SampleTelemetryExtension",
                distribution,
            )
        ],
    )
    clear_entry_point_cache()

    settings = ProjectSettings(
        extensions=["core.extensions.sample.SampleTelemetryExtension"],
    )
    manifests = settings.active_extensions()
    assert len(manifests) == 1

    manifest = manifests[0]
    assert manifest.label == "telemetry"
    assert manifest.sources == ("settings", "entry_point")
    assert manifest.package == "pkg"
    assert manifest.version == "1.2.3"

    entry_manifest = manifest_from_import_path("core.extensions.sample.SampleTelemetryExtension")
    merged = manifest.merged_with(entry_manifest)
    assert merged.sources == ("settings", "entry_point")


def test_entry_point_only_extension(monkeypatch):
    monkeypatch.setattr(
        "importlib.metadata.entry_points",
        lambda: [FakeEntryPoint("plugin", "pkg.module", "PluginExtension")],
    )
    clear_entry_point_cache()

    settings = ProjectSettings(extensions=[])
    manifests = settings.active_extensions()
    assert [manifest.import_path for manifest in manifests] == ["pkg.module.PluginExtension"]
    assert manifests[0].sources == ("entry_point",)


def test_extension_disable_blocks_entry_point(monkeypatch):
    monkeypatch.setattr(
        "importlib.metadata.entry_points",
        lambda: [FakeEntryPoint("plugin", "pkg.module", "PluginExtension")],
    )
    clear_entry_point_cache()

    settings = ProjectSettings(extensions=[], extensions_disable=["plugin"])
    assert settings.active_extensions() == []


def test_register_extension_records_failure_metrics_and_events():
    metrics_state = init_metrics(_metrics_config())
    tracing_state = init_tracing(_tracing_config())
    emitter = init_event_emitter(metrics_state, tracing_state)
    captured: list[Any] = []
    emitter.register_sink(lambda event: captured.append(event))

    module_name = "core.tests.failure_extension"
    module = ModuleType(module_name)
    module.FailingExtension = FailingExtension
    sys.modules[module_name] = module
    manifest = manifest_from_import_path(f"{module_name}.FailingExtension")
    context = ExtensionContext(
        settings=ProjectSettings(extensions=[manifest.import_path]),
        metrics=metrics_state,
        tracing=tracing_state,
        events=emitter,
    )

    try:
        with pytest.raises(RuntimeError):
            register_extension(manifest, context)
    finally:
        sys.modules.pop(module_name, None)

    failure_total = metrics_state.registry.get_sample_value(
        "yayay_extension_load_total",
        labels={"extension": "test.failure", "outcome": "failure"},
    )
    assert failure_total == pytest.approx(1.0)
    failure_counter = metrics_state.registry.get_sample_value(
        "yayay_extension_load_failures_total",
        labels={"extension": "test.failure"},
    )
    assert failure_counter == pytest.approx(1.0)
    event_names = [event.name for event in captured]
    assert "extension.load.start" in event_names
    assert "extension.load.failure" in event_names


def test_reference_extension_emits_metrics_traces_and_events(monkeypatch):
    metrics_state = init_metrics(_metrics_config())
    tracing_state = init_tracing(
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
    emitter = init_event_emitter(metrics_state, tracing_state)
    events: list[Any] = []
    emitter.register_sink(lambda event: events.append(event))

    spans: dict[str, dict[str, Any]] = {}

    class _DummySpan:
        def __init__(self, name: str) -> None:
            self.name = name
            self.attributes: dict[str, Any] = {}

        def set_attribute(self, key: str, value: Any) -> None:
            self.attributes[key] = value

        def __enter__(self) -> _DummySpan:
            return self

        def __exit__(self, exc_type, exc, tb) -> None:
            spans[self.name] = dict(self.attributes)

    class _DummyTracer:
        def start_as_current_span(self, name: str) -> _DummySpan:
            return _DummySpan(name)

    monkeypatch.setattr("core.extensions.reference.trace.get_tracer", lambda _: _DummyTracer())

    extension = ReferenceObservabilityExtension()
    context = ExtensionContext(
        settings=ProjectSettings(),
        metrics=metrics_state,
        tracing=tracing_state,
        events=emitter,
    )

    extension.setup(context)

    registry = metrics_state.registry
    assert registry is not None
    gauge_value = registry.get_sample_value(
        "yayay_extension_reference_ready",
        labels={"extension": "reference.observability"},
    )
    counter_value = registry.get_sample_value(
        "yayay_extension_reference_bootstrap_total",
        labels={"extension": "reference.observability"},
    )
    assert gauge_value == pytest.approx(1.0)
    assert counter_value == pytest.approx(1.0)

    assert events and events[0].name == "extension.reference.bootstrap"
    assert spans["extension.reference.bootstrap"]["extension.key"] == "reference.observability"

    extension.teardown()


def test_extension_contracts_command_outputs_registered_contracts():
    metrics_state = init_metrics(_metrics_config())
    tracing_state = init_tracing(_tracing_config())
    emitter = init_event_emitter(metrics_state, tracing_state)

    extension = ReferenceContractExtension()
    context = ExtensionContext(
        settings=ProjectSettings(),
        metrics=metrics_state,
        tracing=tracing_state,
        events=emitter,
    )
    extension.setup(context)

    buffer = StringIO()
    call_command("extension_contracts", stdout=buffer)
    output = buffer.getvalue()
    assert "persona.preference.sync" in output
    assert "reference.contract" in output

    json_buffer = StringIO()
    call_command("extension_contracts", "--format", "json", stdout=json_buffer)
    payload = json.loads(json_buffer.getvalue())
    assert payload
    assert payload[0]["extension_key"] == "reference.contract"
    assert payload[0]["name"] == "persona.preference.sync"
