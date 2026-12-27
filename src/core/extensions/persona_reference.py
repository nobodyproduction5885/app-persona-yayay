"""Reference extension contributing persona preference overrides."""

from __future__ import annotations

from personas.extensions.base import PersonaPreferenceExtension, PronounChoice, TimezoneChoice


class PersonaReferenceExtension(PersonaPreferenceExtension):
    """Demonstration extension that adds sample pronoun and timezone overrides."""

    key = "personas.reference"
    name = "Persona Reference Overrides"
    version = "1.0.0"
    description = "Provides example pronoun and timezone suggestions for personas."

    def augment_pronoun_choices(self, choices: list[PronounChoice]) -> None:
        choices.append(PronounChoice(value="Xe/Xem", label="Xe/Xem (neopronouns)"))
        choices.append(PronounChoice(value="Zie/Hir", label="Zie/Hir (neopronouns)"))

    def augment_timezone_choices(self, choices: list[TimezoneChoice]) -> None:
        choices.append(TimezoneChoice(value="Pacific/Apia", label="Pacific/Apia"))
        choices.append(TimezoneChoice(value="Africa/Accra", label="Africa/Accra"))

