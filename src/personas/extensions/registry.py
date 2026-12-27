"""Helpers for aggregating persona preference contributions from extensions."""

from __future__ import annotations

import logging
from core.extensions.registry import get_extensions

from .base import PreferenceOverrides, PersonaPreferenceExtension, PronounChoice, TimezoneChoice

_LOGGER = logging.getLogger(__name__)


def _iter_preference_extensions() -> list[PersonaPreferenceExtension]:
    extensions = []
    for extension in get_extensions():
        if isinstance(extension, PersonaPreferenceExtension):
            extensions.append(extension)
    return extensions


def collect_preference_overrides() -> PreferenceOverrides:
    """Return the combined pronoun and timezone overrides from registered extensions."""

    pronouns: list[PronounChoice] = []
    timezones: list[TimezoneChoice] = []
    for extension in _iter_preference_extensions():
        try:
            extension.augment_pronoun_choices(pronouns)
            extension.augment_timezone_choices(timezones)
        except Exception:  # pragma: no cover - defensive guard around third-party code
            _LOGGER.exception(
                "Persona preference extension failed", extra={"extension": extension.key}
            )
    return PreferenceOverrides(pronouns=pronouns, timezones=timezones)


__all__ = [
    "collect_preference_overrides",
    "PreferenceOverrides",
    "PronounChoice",
    "TimezoneChoice",
]

