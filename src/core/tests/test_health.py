from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from django.test import Client
from kombu.exceptions import KombuError

from core.health import (
    ComponentStatus,
    HealthProbe,
    check_celery,
    check_email,
    collect_health_data,
    invalidate_health_metadata_cache,
    iter_health_probes,
    register_health_probe,
    reset_health_probes,
)
from core.observability import EventEmitter, set_event_emitter


@pytest.fixture(autouse=True)
def _reset_registry() -> Iterator[None]:
    """Ensure each test runs with a clean probe registry."""

    reset_health_probes()
    yield
    reset_health_probes()


@pytest.fixture(autouse=True)
def _reset_metadata_cache() -> Iterator[None]:
    """Guarantee metadata caching does not leak between tests."""

    invalidate_health_metadata_cache()
    yield
    invalidate_health_metadata_cache()


def _status(state: str, latency: float = 0.1, detail: str | None = None) -> ComponentStatus:
    return ComponentStatus(state, latency, detail=detail)


def test_collect_health_data_success() -> None:
    register_health_probe(
        HealthProbe("database", lambda: _status("ok", 0.01), critical=True),
        replace=True,
    )
    register_health_probe(
        HealthProbe("cache", lambda: _status("ok", 0.02), critical=True),
        replace=True,
    )
    register_health_probe(
        HealthProbe("celery", lambda: _status("ok", 0.02), critical=False),
        replace=True,
    )
    register_health_probe(
        HealthProbe(
            "email", lambda: _status("ok", 0.01, detail="console backend active"), critical=False
        ),
        replace=True,
    )

    payload = collect_health_data()

    assert payload["status"] == "ok"
    assert set(payload["components"]) == {"database", "cache", "celery", "email"}
    assert payload["metadata"]["application"]["name"] == "yayay"
    assert payload["components"]["celery"]["critical"] is False


def test_collect_health_data_degraded_optional() -> None:
    register_health_probe(
        HealthProbe("database", lambda: _status("ok", 0.01), critical=True),
        replace=True,
    )
    register_health_probe(
        HealthProbe("cache", lambda: _status("ok", 0.02), critical=True),
        replace=True,
    )
    register_health_probe(
        HealthProbe(
            "celery", lambda: _status("degraded", 0.03, detail="no worker"), critical=False
        ),
        replace=True,
    )

    payload = collect_health_data()

    assert payload["status"] == "degraded"
    assert payload["components"]["celery"]["status"] == "degraded"
    assert payload["components"]["celery"]["critical"] is False


def test_collect_health_data_failure() -> None:
    register_health_probe(
        HealthProbe("database", lambda: _status("error", 1.23, detail="boom"), critical=True),
        replace=True,
    )
    register_health_probe(
        HealthProbe("cache", lambda: _status("ok", 0.02), critical=True),
        replace=True,
    )

    payload = collect_health_data()

    assert payload["status"] == "error"
    assert payload["components"]["database"]["status"] == "error"


def test_register_health_probe_duplicate() -> None:
    with pytest.raises(ValueError):
        register_health_probe(HealthProbe("database", lambda: _status("ok")))


def test_register_health_probe_replace() -> None:
    register_health_probe(HealthProbe("custom", lambda: _status("ok"), tags=("initial",)))

    register_health_probe(
        HealthProbe("custom", lambda: _status("degraded", detail="stale"), critical=False),
        replace=True,
    )

    payload = collect_health_data()

    assert payload["components"]["custom"]["status"] == "degraded"
    assert payload["components"]["custom"]["critical"] is False
    assert payload["components"]["custom"].get("tags", []) == []


def test_reset_health_probes_without_defaults() -> None:
    register_health_probe(HealthProbe("custom", lambda: _status("ok"), critical=False))
    reset_health_probes(default=False)

    assert tuple(iter_health_probes()) == ()


def test_collect_health_data_optional_exception() -> None:
    register_health_probe(
        HealthProbe("celery", lambda: (_ for _ in ()).throw(RuntimeError("boom")), critical=False),
        replace=True,
    )

    payload = collect_health_data()

    assert payload["status"] == "degraded"
    assert payload["components"]["celery"]["status"] == "degraded"
    assert "boom" in payload["components"]["celery"].get("detail", "")


def test_collect_health_data_critical_exception() -> None:
    register_health_probe(
        HealthProbe("database", lambda: (_ for _ in ()).throw(RuntimeError("critical boom"))),
        replace=True,
    )

    payload = collect_health_data()

    assert payload["status"] == "error"
    assert payload["components"]["database"]["status"] == "error"
    assert "critical boom" in payload["components"]["database"].get("detail", "")


def test_collect_health_data_emits_event() -> None:
    emitter = EventEmitter()
    captured: list[str] = []

    def _capture(event) -> None:
        captured.append(event.severity)

    emitter.register_sink(_capture)
    set_event_emitter(emitter)
    try:
        collect_health_data()
    finally:
        set_event_emitter(None)

    assert captured and captured[0] in {"info", "warning", "error"}


def test_health_endpoint_success() -> None:
    register_health_probe(
        HealthProbe("database", lambda: _status("ok"), critical=True),
        replace=True,
    )
    register_health_probe(
        HealthProbe("cache", lambda: _status("ok"), critical=True),
        replace=True,
    )
    register_health_probe(
        HealthProbe("celery", lambda: _status("ok"), critical=False),
        replace=True,
    )
    register_health_probe(
        HealthProbe("email", lambda: _status("ok"), critical=False),
        replace=True,
    )

    client = Client()
    response = client.get("/health/")

    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    assert body["status"] == "ok"
    assert body["components"]["email"]["critical"] is False
    assert response.headers["Cache-Control"] == "no-store"


def test_health_endpoint_degraded_optional() -> None:
    register_health_probe(
        HealthProbe("database", lambda: _status("ok"), critical=True),
        replace=True,
    )
    register_health_probe(
        HealthProbe("cache", lambda: _status("ok"), critical=True),
        replace=True,
    )
    register_health_probe(
        HealthProbe("celery", lambda: _status("degraded", detail="worker offline"), critical=False),
        replace=True,
    )

    client = Client()
    response = client.get("/health/")

    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    assert body["status"] == "degraded"
    assert body["components"]["celery"]["status"] == "degraded"


def test_health_endpoint_failure() -> None:
    register_health_probe(
        HealthProbe("database", lambda: _status("ok"), critical=True),
        replace=True,
    )
    register_health_probe(
        HealthProbe("cache", lambda: _status("error", detail="cache offline"), critical=True),
        replace=True,
    )

    client = Client()
    response = client.get("/health/")

    assert response.status_code == 503
    body: dict[str, Any] = response.json()
    assert body["components"]["cache"]["status"] == "error"


def test_metadata_lookup_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = {"count": 0}

    def _fake_version(package: str) -> str:
        calls["count"] += 1
        return "9.9.9"

    monkeypatch.setattr("core.health.metadata.version", _fake_version)

    collect_health_data()
    collect_health_data()

    assert calls["count"] == 1

    invalidate_health_metadata_cache()
    collect_health_data()

    assert calls["count"] == 2


def test_check_celery_handles_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    class _ExplodingInspect:
        def ping(self) -> None:
            raise KombuError("connection lost")

    class _StubControl:
        def __init__(self) -> None:
            self._inspect = _ExplodingInspect()

        def inspect(
            self, timeout: float
        ) -> _ExplodingInspect:  # pragma: no cover - signature parity
            return self._inspect

    class _StubCurrentApp:
        def __init__(self) -> None:
            self._app = type("App", (), {"control": _StubControl()})()

        def _get_current_object(self) -> Any:
            return self._app

    monkeypatch.setattr("core.health.current_app", _StubCurrentApp())

    status = check_celery()

    assert status.status == "degraded"
    assert "connection lost" in (status.detail or "")


def test_check_email_dummy_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    class DummyEmailBackend:
        host = ""
        port = 25

    DummyEmailBackend.__module__ = "django.core.mail.backends.dummy"

    monkeypatch.setattr(
        "core.health.get_connection", lambda fail_silently=False: DummyEmailBackend()
    )

    status = check_email()

    assert status.status == "degraded"
    assert "dummy email backend" in (status.detail or "")


def test_check_email_missing_host(monkeypatch: pytest.MonkeyPatch) -> None:
    class MissingHostBackend:
        host = ""
        port = 587

    MissingHostBackend.__module__ = "custom.smtp"

    monkeypatch.setattr(
        "core.health.get_connection", lambda fail_silently=False: MissingHostBackend()
    )

    status = check_email()

    assert status.status == "degraded"
    assert status.detail == "email host is not configured"
