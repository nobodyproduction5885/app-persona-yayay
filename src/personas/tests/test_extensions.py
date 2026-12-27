"""Tests for persona extension registry helpers."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from personas.extensions.base import PersonaPreferenceExtension, PronounChoice, TimezoneChoice
from personas.extensions.registry import collect_preference_overrides


class _StubPreferenceExtension(PersonaPreferenceExtension):
    key = "stub.preferences"

    def augment_pronoun_choices(self, choices):
        choices.append(PronounChoice(value="She/Her", label="She/Her"))

    def augment_timezone_choices(self, choices):
        choices.append(TimezoneChoice(value="Asia/Singapore", label="Asia/Singapore"))


class _ExplodingExtension(PersonaPreferenceExtension):
    key = "stub.exploding"

    def augment_pronoun_choices(self, choices):
        raise RuntimeError("boom")

    def augment_timezone_choices(self, choices):
        raise RuntimeError("boom")


def test_collect_preference_overrides_filters_extensions(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "personas.extensions.registry.get_extensions",
        lambda: [_StubPreferenceExtension(), _ExplodingExtension(), SimpleNamespace()],
    )

    overrides = collect_preference_overrides()

    assert any(choice.value == "She/Her" for choice in overrides.pronouns)
    assert any(choice.value == "Asia/Singapore" for choice in overrides.timezones)

