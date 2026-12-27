"""Tests for persona health probes."""

from __future__ import annotations

import pytest

from personas.health import _SAMPLE_LIMIT, check_persona_preferences


def test_check_persona_preferences_returns_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "personas.health._iter_persona_timezones",
        lambda limit=_SAMPLE_LIMIT: iter(["UTC", "Europe/London"]),
    )

    status = check_persona_preferences()

    assert status.status == "ok"
    assert status.detail is None


def test_check_persona_preferences_reports_invalid(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "personas.health._iter_persona_timezones",
        lambda limit=_SAMPLE_LIMIT: iter(["UTC", "Invalid/Zone"]),
    )

    status = check_persona_preferences()

    assert status.status == "degraded"
    assert "Invalid/Zone" in (status.detail or "")


__all__ = ["test_check_persona_preferences_returns_ok", "test_check_persona_preferences_reports_invalid"]

