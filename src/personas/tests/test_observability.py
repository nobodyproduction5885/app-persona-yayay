"""Tests covering persona observability helpers."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from personas.observability import (
    record_persona_created,
    record_persona_deleted,
    record_persona_operation,
)


class _StubMetric:
    def __init__(self) -> None:
        self.calls: list[dict[str, str]] = []
        self.increments: list[dict[str, str]] = []
        self.observations: list[tuple[dict[str, str], float]] = []
        self._last_labels: dict[str, str] | None = None

    def labels(self, **labels: str) -> _StubMetric:
        self.calls.append(labels)
        self._last_labels = labels
        return self

    def inc(self) -> None:
        if self._last_labels is None:
            raise AssertionError("inc() called before labels()")
        self.increments.append(self._last_labels)

    def observe(self, value: float) -> None:
        if self._last_labels is None:
            raise AssertionError("observe() called before labels()")
        self.observations.append((self._last_labels, value))


class _StubEmitter:
    def __init__(self) -> None:
        self.events: list[SimpleNamespace] = []

    def emit(
        self,
        name: str,
        *,
        severity: str = "info",
        payload: dict | None = None,
        context: dict | None = None,
    ) -> SimpleNamespace:
        event = SimpleNamespace(
            name=name,
            severity=severity,
            payload=dict(payload or {}),
            context=dict(context or {}),
        )
        self.events.append(event)
        return event


@pytest.fixture(name="observability_testbed")
def observability_testbed_fixture(monkeypatch: pytest.MonkeyPatch) -> tuple:
    metrics = SimpleNamespace(
        created=_StubMetric(),
        updated=_StubMetric(),
        deleted=_StubMetric(),
        write_latency=_StubMetric(),
        default_labels={"env": "test"},
    )
    emitter = _StubEmitter()

    monkeypatch.setattr("personas.observability._ensure_metrics", lambda: metrics)
    monkeypatch.setattr("personas.observability._safe_tracing_state", lambda: None)
    monkeypatch.setattr("personas.observability._safe_emitter", lambda: emitter)

    return metrics, emitter


def test_record_persona_created_updates_metrics_and_events(
    observability_testbed: tuple,
) -> None:
    metrics, emitter = observability_testbed

    record_persona_created(persona_id=1, user_id=2, elapsed_ms=25.0)

    assert metrics.created.increments == [{"outcome": "success", "env": "test"}]
    assert metrics.write_latency.observations == [
        ({"operation": "create", "outcome": "success", "env": "test"}, pytest.approx(0.025))
    ]

    assert emitter.events
    event = emitter.events[0]
    assert event.name == "personas.preferences.create"
    assert event.payload["persona_id"] == 1
    assert event.payload["user_id"] == 2


def test_record_persona_operation_emits_error_event(observability_testbed: tuple) -> None:
    metrics, emitter = observability_testbed

    record_persona_operation(
        "delete",
        persona_id=5,
        user_id=6,
        elapsed_ms=10.0,
        outcome="error",
    )

    assert metrics.deleted.increments == [{"outcome": "error", "env": "test"}]
    assert metrics.write_latency.observations == [
        ({"operation": "delete", "outcome": "error", "env": "test"}, pytest.approx(0.01))
    ]

    assert emitter.events
    assert emitter.events[0].severity == "error"


def test_record_persona_operation_traces_attributes(
    monkeypatch: pytest.MonkeyPatch, observability_testbed: tuple
) -> None:
    metrics, emitter = observability_testbed
    attributes: dict[str, object] = {}

    class _Span:
        def __enter__(self) -> _Span:
            return self

        def __exit__(self, exc_type, exc, tb) -> None:
            return None

        def set_attribute(self, key: str, value: object) -> None:
            attributes[key] = value

    class _Tracer:
        def start_as_current_span(self, name: str) -> _Span:
            attributes["span_name"] = name
            return _Span()

    monkeypatch.setattr("personas.observability._safe_tracing_state", lambda: object())
    monkeypatch.setattr("personas.observability.trace.get_tracer", lambda name: _Tracer())

    record_persona_operation("update", persona_id=7, user_id=9, elapsed_ms=12.5)

    assert attributes["span_name"] == "personas.preferences.update"
    assert attributes["persona.id"] == 7
    assert attributes["persona.user_id"] == 9
    assert attributes["persona.elapsed_ms"] == pytest.approx(12.5)
    # Ensure metrics and events still operate when tracing is active.
    assert metrics.updated.increments == [{"outcome": "success", "env": "test"}]
    assert emitter.events[-1].name == "personas.preferences.update"


def test_record_persona_deleted_routes_to_operation(observability_testbed: tuple) -> None:
    metrics, emitter = observability_testbed

    record_persona_deleted(persona_id=11, user_id=12, elapsed_ms=8.0)

    assert metrics.deleted.increments == [{"outcome": "success", "env": "test"}]
    assert emitter.events[0].name == "personas.preferences.delete"

