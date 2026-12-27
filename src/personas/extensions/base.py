"""Extension interfaces for persona preference customisation."""

from __future__ import annotations

from dataclasses import dataclass

from core.extensions.base import BaseExtension


@dataclass(frozen=True, slots=True)
class PronounChoice:
    """Structured representation of a suggested pronoun value."""

    value: str
    label: str


@dataclass(frozen=True, slots=True)
class TimezoneChoice:
    """Structured representation of an additional timezone choice."""

    value: str
    label: str


@dataclass(frozen=True, slots=True)
class PreferenceOverrides:
    """Aggregated preference contributions from extensions."""

    pronouns: list[PronounChoice]
    timezones: list[TimezoneChoice]


class PersonaPreferenceExtension(BaseExtension):
    """Base class for extensions that customise persona preference inputs."""

    def augment_pronoun_choices(self, choices: list[PronounChoice]) -> None:
        """Append additional pronoun suggestions to the provided list."""

    def augment_timezone_choices(self, choices: list[TimezoneChoice]) -> None:
        """Append additional timezone options to the provided list."""


__all__ = [
    "PersonaPreferenceExtension",
    "PreferenceOverrides",
    "PronounChoice",
    "TimezoneChoice",
]

