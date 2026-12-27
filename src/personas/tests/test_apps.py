"""Tests for the personas application configuration."""

from __future__ import annotations

from types import SimpleNamespace

from personas.apps import PersonasConfig


def test_personas_config_registers_health_probe(monkeypatch) -> None:
    recorded: dict[str, object] = {}

    def fake_register(probe, *, replace: bool) -> None:
        recorded["probe"] = probe
        recorded["replace"] = replace

    def fake_health_probe(name, check, critical, tags):
        recorded["health_probe_args"] = (name, check, critical, tags)
        return SimpleNamespace(name=name)

    monkeypatch.setattr("personas.apps.register_health_probe", fake_register)
    monkeypatch.setattr("personas.apps.HealthProbe", fake_health_probe)

    module = __import__("personas")
    config = PersonasConfig("personas", module)
    config.ready()

    assert recorded["replace"] is True
    name, check, critical, tags = recorded["health_probe_args"]
    assert name == "personas.preferences"
    assert callable(check)
    assert critical is False
    assert tags == ("personas", "preferences")
    assert recorded["probe"].name == "personas.preferences"

