"""Tests covering collectives application configuration bootstrapping."""

from __future__ import annotations

from typing import Any

import pytest
from django.apps import apps
from django.conf import settings

from core.health import iter_health_probes, reset_health_probes


@pytest.fixture(autouse=True)
def _restore_collectives_handles() -> None:
    """Ensure collectives extension handles do not leak between tests."""

    yield

    if hasattr(settings, "COLLECTIVE_EXTENSION_HANDLES"):
        delattr(settings, "COLLECTIVE_EXTENSION_HANDLES")


def _collective_probe_names() -> set[str]:
    return {probe.name for probe in iter_health_probes()}


def _set_instrumentation(monkeypatch: pytest.MonkeyPatch, **values: Any) -> None:
    for key, value in values.items():
        monkeypatch.setattr(settings, key, value, raising=False)


def _reset_health_registry(default: bool = True) -> None:
    reset_health_probes(default=default)


def _reset_bootstrap_state() -> None:
    from collectives.apps import CollectivesConfig

    CollectivesConfig._bootstrapped = False


@pytest.mark.django_db
def test_collectives_ready_registers_probe_without_instrumentation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Even without instrumentation, the audit probe should be registered."""

    from collectives.apps import CollectivesConfig

    previous = CollectivesConfig._bootstrapped
    _reset_bootstrap_state()
    _reset_health_registry(default=False)

    _set_instrumentation(
        monkeypatch,
        settings_profile=None,
        METRICS_STATE=None,
        TRACING_STATE=None,
        EVENT_EMITTER=None,
    )

    calls: list[tuple[Any, ...]] = []

    def fake_bootstrap(*args: Any) -> tuple[Any, ...]:
        calls.append(args)
        return ()

    monkeypatch.setattr(
        "collectives.extensions.bootstrap.bootstrap_collective_extensions",
        fake_bootstrap,
    )

    try:
        app_config = apps.get_app_config("collectives")
        app_config.ready()
        assert "collectives.audit" in _collective_probe_names()
        assert not calls, "Bootstrap should not execute when instrumentation is missing"
        assert not hasattr(settings, "COLLECTIVE_EXTENSION_HANDLES")
    finally:
        CollectivesConfig._bootstrapped = previous
        _reset_health_registry()


@pytest.mark.django_db
def test_collectives_ready_bootstraps_extensions_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Collectives ready bootstraps extensions exactly once when instrumentation exists."""

    from collectives.apps import CollectivesConfig

    previous = CollectivesConfig._bootstrapped
    _reset_bootstrap_state()
    _reset_health_registry(default=False)

    profile = object()
    metrics = object()
    tracing = object()
    events = object()

    _set_instrumentation(
        monkeypatch,
        settings_profile=profile,
        METRICS_STATE=metrics,
        TRACING_STATE=tracing,
        EVENT_EMITTER=events,
    )

    handles = ("handle-1",)
    calls: list[tuple[Any, ...]] = []

    def fake_bootstrap(
        provided_profile: Any,
        provided_metrics: Any,
        provided_tracing: Any,
        provided_events: Any,
    ) -> tuple[str, ...]:
        calls.append((provided_profile, provided_metrics, provided_tracing, provided_events))
        return handles

    monkeypatch.setattr(
        "collectives.extensions.bootstrap.bootstrap_collective_extensions",
        fake_bootstrap,
    )

    try:
        app_config = apps.get_app_config("collectives")
        app_config.ready()
        app_config.ready()  # Should be a no-op on subsequent calls.

        assert calls == [(profile, metrics, tracing, events)]
        assert settings.COLLECTIVE_EXTENSION_HANDLES == handles
        assert "collectives.audit" in _collective_probe_names()
    finally:
        CollectivesConfig._bootstrapped = previous
        _reset_health_registry()
        if hasattr(settings, "COLLECTIVE_EXTENSION_HANDLES"):
            delattr(settings, "COLLECTIVE_EXTENSION_HANDLES")
