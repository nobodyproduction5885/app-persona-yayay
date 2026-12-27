import logging

from django.apps import AppConfig

from core.health import HealthProbe, register_health_probe

_LOGGER = logging.getLogger(__name__)


class PersonasConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "personas"

    def ready(self) -> None:  # noqa: D401 - consistent docstring style not required
        super().ready()

        try:
            from .health import check_persona_preferences
        except Exception as import_error:  # pragma: no cover - defensive guard
            _LOGGER.exception("Failed to import persona health probe", exc_info=import_error)
            return

        probe = HealthProbe(
            "personas.preferences",
            check_persona_preferences,
            critical=False,
            tags=("personas", "preferences"),
        )
        register_health_probe(probe, replace=True)
