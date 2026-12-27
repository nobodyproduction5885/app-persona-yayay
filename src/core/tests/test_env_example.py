"""Regression tests for the checked-in minimal local environment example."""

from __future__ import annotations

import os
from pathlib import Path
from unittest import mock

from core.configuration import ProjectSettings

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_ENV_EXAMPLE = _PROJECT_ROOT / "config" / ".env.example"


def test_checked_in_environment_example_is_parseable() -> None:
    """The documented copy-to-root workflow must load without validation errors."""

    assert _ENV_EXAMPLE.is_file()
    with mock.patch.dict(os.environ, {}, clear=True):
        settings = ProjectSettings(_env_file=_ENV_EXAMPLE)

    assert settings.debug is True
    assert settings.database_url == "sqlite:///db.sqlite3"
    assert settings.cache_url == ""
    assert settings.redis_url == ""
    assert settings.metrics_enabled is False
    assert settings.metrics_endpoint_enabled is False
    assert settings.tracing_enabled is False
    assert settings.extensions == []
    assert settings.extensions_autodiscover is False
    assert settings.collectives_extensions == []
    assert settings.collectives_extensions_autodiscover is False
    assert settings.resolved_session_cookie_secure() is False
    assert settings.resolved_csrf_cookie_secure() is False
