"""Pytest configuration for the Yayay project."""

from __future__ import annotations

import os
import sys
from importlib import util
from pathlib import Path

import django
from django.apps import apps

_PROJECT_ROOT = Path(__file__).resolve().parent
_SRC_PATH = _PROJECT_ROOT / "src"
if str(_SRC_PATH) not in sys.path:
    sys.path.insert(0, str(_SRC_PATH))

_HAS_MIGRATED = False
_HAS_PYTEST_DJANGO = util.find_spec("pytest_django") is not None


def _ensure_django_setup() -> None:
    """Ensure Django is configured and, when necessary, migrations are applied."""

    global _HAS_MIGRATED
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "yayay.settings")
    if not os.environ.get("DATABASE_URL"):
        # Use an in-memory database so "pytest" runs do not create files when the
        # pytest-django plugin is unavailable to manage dedicated test databases.
        os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

    if not apps.ready:
        django.setup()

    if not _HAS_PYTEST_DJANGO and not _HAS_MIGRATED:
        from django.core.management import call_command
        from django.test.utils import setup_test_environment

        setup_test_environment()
        if os.environ.get("PYTEST_SKIP_MIGRATIONS") == "1":
            # Local/dev shells can skip expensive migrations when exercising
            # pure-unit tests that mock database access.
            _HAS_MIGRATED = True
            return
        call_command("migrate", run_syncdb=True, verbosity=0)
        _HAS_MIGRATED = True


def pytest_configure(config) -> None:
    """Hook executed by pytest before collection begins."""

    config.addinivalue_line(
        "markers",
        "django_db: mark test as requiring database access when pytest-django is unavailable",
    )
    _ensure_django_setup()
