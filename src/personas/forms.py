"""Forms for persona presentation layer that depend on domain contracts."""

from __future__ import annotations

from django import forms
from django.conf import settings

from core.timezones import TIMEZONE_CHOICES, get_timezone_label, is_supported_timezone
from personas.domain.entities import PersonaCreate, PersonaImage, PersonaUpdate
from personas.extensions.base import PronounChoice
from personas.extensions.registry import collect_preference_overrides


def _to_persona_image(uploaded) -> PersonaImage | None:
    if not uploaded:
        return None
    content = uploaded.read()
    uploaded.seek(0)
    return PersonaImage(
        filename=getattr(uploaded, "name", "persona-image"),
        content=content,
        content_type=getattr(uploaded, "content_type", None),
    )


class PersonaForm(forms.Form):
    """Form that validates persona data against the domain contract."""

    name = forms.CharField(max_length=50, label="Name")
    description = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 4, "cols": 40}), label="Description"
    )
    public = forms.BooleanField(required=False, label="Public")
    image = forms.ImageField(required=False, label="Avatar Image")
    pronouns = forms.CharField(
        max_length=50,
        required=False,
        label="Pronouns",
        help_text="Optional pronoun set such as she/her or they/them.",
        widget=forms.TextInput(attrs={"placeholder": "They/Them"}),
    )
    timezone = forms.ChoiceField(
        choices=TIMEZONE_CHOICES,
        label="Timezone",
        initial=settings.TIME_ZONE,
        help_text="Used for availability planning and scheduled content.",
    )

    def __init__(
        self,
        *args,
        user_id: int | None = None,
        allow_image_removal: bool = False,
        **kwargs,
    ) -> None:
        self._user_id = user_id
        super().__init__(*args, **kwargs)
        overrides = collect_preference_overrides()
        self.pronoun_suggestions: list[PronounChoice] = []
        self.pronoun_suggestions_id: str | None = None
        seen_pronouns: set[str] = set()
        for choice in overrides.pronouns:
            value = choice.value.strip()
            if not value or value in seen_pronouns:
                continue
            seen_pronouns.add(value)
            self.pronoun_suggestions.append(choice)
        if self.pronoun_suggestions:
            pronoun_field = self.fields["pronouns"]
            list_id_base = f"{self.add_prefix('pronouns')}-choices"
            sanitized_list_id = "".join(
                ch if ch.isalnum() or ch in {"-", "_"} else "-" for ch in list_id_base
            )
            self.pronoun_suggestions_id = sanitized_list_id
            pronoun_field.widget.attrs.setdefault("list", sanitized_list_id)

        timezone_field = self.fields["timezone"]
        timezone_field.choices = list(TIMEZONE_CHOICES)
        existing_identifiers = {value for value, _ in timezone_field.choices}
        for choice in overrides.timezones:
            value = choice.value
            if value in existing_identifiers:
                continue
            timezone_field.choices.insert(0, (value, choice.label))
            existing_identifiers.add(value)

        if allow_image_removal:
            self.fields["remove_image"] = forms.BooleanField(
                required=False,
                label="Remove existing image",
                help_text="Select to remove the stored persona avatar.",
            )
        if "timezone" not in self.initial:
            self.initial["timezone"] = settings.TIME_ZONE

        timezone_key = self.add_prefix("timezone")
        candidate_values: list[str] = []
        if self.is_bound:
            data_value = self.data.get(timezone_key)
            if isinstance(data_value, str):
                candidate_values.append(data_value)
        initial_value = self.initial.get("timezone")
        if isinstance(initial_value, str):
            candidate_values.append(initial_value)

        existing_identifiers = {value for value, _ in timezone_field.choices}
        for value in candidate_values:
            if not value or value in existing_identifiers:
                continue
            if is_supported_timezone(value):
                timezone_field.choices.insert(0, (value, get_timezone_label(value)))
                existing_identifiers.add(value)

    def to_create_command(self) -> PersonaCreate:
        if not self.is_valid():  # pragma: no cover - defensive programming
            raise ValueError("PersonaForm must be valid before building command")
        if self._user_id is None:  # pragma: no cover - sanity check
            raise ValueError("user_id is required to create a persona")
        pronouns = self.cleaned_data.get("pronouns") or None
        if isinstance(pronouns, str):
            pronouns = pronouns.strip() or None
        return PersonaCreate(
            user_id=self._user_id,
            name=self.cleaned_data["name"],
            description=self.cleaned_data["description"],
            public=self.cleaned_data["public"],
            image=_to_persona_image(self.cleaned_data.get("image")),
            pronouns=pronouns,
            timezone=self.cleaned_data.get("timezone"),
        )

    def to_update_command(self) -> PersonaUpdate:
        if not self.is_valid():  # pragma: no cover - defensive programming
            raise ValueError("PersonaForm must be valid before building command")
        remove_image = self.cleaned_data.get("remove_image", False)
        pronouns = self.cleaned_data.get("pronouns") or None
        if isinstance(pronouns, str):
            pronouns = pronouns.strip() or None
        return PersonaUpdate(
            name=self.cleaned_data["name"],
            description=self.cleaned_data["description"],
            public=self.cleaned_data["public"],
            image=_to_persona_image(self.cleaned_data.get("image")),
            remove_image=bool(remove_image),
            pronouns=pronouns,
            timezone=self.cleaned_data.get("timezone"),
        )
