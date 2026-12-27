"""Collectives application configuration and startup hooks."""

from __future__ import annotations

import logging
from typing import ClassVar

from django.apps import AppConfig
from django.conf import settings


_LOGGER = logging.getLogger(__name__)


class CollectivesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "collectives"
    verbose_name = "Collectives"

    _bootstrapped: ClassVar[bool] = False

    def ready(self) -> None:
        if CollectivesConfig._bootstrapped:
            return

        CollectivesConfig._bootstrapped = True
        from .health import register_collectives_health_probe

        register_collectives_health_probe()

        try:
            from collectives.extensions.bootstrap import bootstrap_collective_extensions

            profile = getattr(settings, "settings_profile", None)
            metrics_state = getattr(settings, "METRICS_STATE", None)
            tracing_state = getattr(settings, "TRACING_STATE", None)
            events = getattr(settings, "EVENT_EMITTER", None)

            if not all((profile, metrics_state, tracing_state, events)):
                _LOGGER.debug(
                    "collectives.apps: skipping extension bootstrap (settings incomplete)",
                )
                return

            handles = bootstrap_collective_extensions(
                profile,
                metrics_state,
                tracing_state,
                events,
            )
            settings.COLLECTIVE_EXTENSION_HANDLES = handles
        except Exception:  # pragma: no cover - bootstrap must not crash startup
            _LOGGER.exception("Failed to bootstrap collectives extensions")
