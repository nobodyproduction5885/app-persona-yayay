"""Unit tests for persona forms mapping to domain commands."""

from __future__ import annotations

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from personas.forms import PersonaForm
from personas.extensions.base import PreferenceOverrides, PronounChoice, TimezoneChoice


def _uploaded_image(name: str) -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new("RGB", (1, 1), "white").save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


def test_to_create_command_builds_domain_payload() -> None:
    image_file = _uploaded_image("avatar.png")
    form = PersonaForm(
        data={
            "name": "Archivist",
            "description": "Curates knowledge",
            "public": "on",
            "pronouns": "They/Them",
            "timezone": "Europe/London",
        },
        files={"image": image_file},
        user_id=1,
    )

    assert form.is_valid()
    command = form.to_create_command()
    assert command.user_id == 1
    assert command.name == "Archivist"
    assert command.description == "Curates knowledge"
    assert command.public is True
    assert command.pronouns == "They/Them"
    assert command.timezone == "Europe/London"
    assert command.image is not None
    assert command.image.filename == "avatar.png"
    assert command.image.content == image_file.file.getvalue()
    assert command.image.content_type == "image/png"


def test_to_update_command_supports_remove_image() -> None:
    form = PersonaForm(
        data={
            "name": "Archivist",
            "description": "Curates knowledge",
            "public": "",
            "remove_image": "on",
            "timezone": "UTC",
        },
        files={},
        user_id=1,
        allow_image_removal=True,
    )

    assert form.is_valid()
    command = form.to_update_command()
    assert command.remove_image is True
    assert command.image is None
    assert command.timezone == "UTC"
    assert command.pronouns is None


def test_to_update_command_handles_new_image() -> None:
    image_file = _uploaded_image("avatar.png")
    form = PersonaForm(
        data={
            "name": "Archivist",
            "description": "Curates knowledge",
            "public": "on",
            "pronouns": "She/Her",
            "timezone": "America/New_York",
        },
        files={"image": image_file},
        user_id=1,
        allow_image_removal=True,
    )

    assert form.is_valid()
    command = form.to_update_command()
    assert command.remove_image is False
    assert command.image is not None
    assert command.image.filename == "avatar.png"
    assert command.image.content == image_file.file.getvalue()
    assert command.pronouns == "She/Her"
    assert command.timezone == "America/New_York"


def test_to_create_command_requires_user_id() -> None:
    form = PersonaForm(
        data={
            "name": "Archivist",
            "description": "Curates knowledge",
            "public": "on",
            "timezone": "UTC",
        }
    )

    assert form.is_valid()
    with pytest.raises(ValueError):
        form.to_create_command()


def test_form_preserves_existing_timezone_not_in_curated_list() -> None:
    form = PersonaForm(
        data={
            "name": "Archivist",
            "description": "Curates knowledge",
            "public": "on",
            "timezone": "Europe/Zurich",
        },
        user_id=2,
        initial={"timezone": "Europe/Zurich"},
    )

    assert form.is_valid()
    assert form.fields["timezone"].choices[0][0] == "Europe/Zurich"
    command = form.to_create_command()
    assert command.timezone == "Europe/Zurich"


def test_form_includes_extension_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    overrides = PreferenceOverrides(
        pronouns=[PronounChoice(value="Xe/Xem", label="Xe/Xem")],
        timezones=[TimezoneChoice(value="Pacific/Apia", label="Pacific/Apia")],
    )
    monkeypatch.setattr("personas.forms.collect_preference_overrides", lambda: overrides)

    form = PersonaForm(user_id=3)

    timezone_choices = dict(form.fields["timezone"].choices)
    assert "Pacific/Apia" in timezone_choices
    assert any(choice.value == "Xe/Xem" for choice in form.pronoun_suggestions)


def test_form_assigns_unique_pronoun_datalist_ids(monkeypatch: pytest.MonkeyPatch) -> None:
    overrides = PreferenceOverrides(
        pronouns=[
            PronounChoice(value="Xe/Xem", label="Xe/Xem"),
            PronounChoice(value="Ze/Zer", label="Ze/Zer"),
        ],
        timezones=[],
    )
    monkeypatch.setattr("personas.forms.collect_preference_overrides", lambda: overrides)

    default_form = PersonaForm(user_id=11)
    prefixed_form = PersonaForm(user_id=12, prefix="modal")

    assert default_form.pronoun_suggestions_id
    assert prefixed_form.pronoun_suggestions_id
    assert default_form.pronoun_suggestions_id != prefixed_form.pronoun_suggestions_id
    assert (
        default_form.fields["pronouns"].widget.attrs["list"]
        == default_form.pronoun_suggestions_id
    )
