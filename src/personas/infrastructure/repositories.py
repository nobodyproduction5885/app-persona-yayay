"""Django-backed repository implementation for personas."""

from __future__ import annotations

from collections.abc import Iterable

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction

from core.timezones import is_supported_timezone
from personas.domain.entities import Persona as PersonaEntity
from personas.domain.entities import PersonaCreate, PersonaUpdate
from personas.domain.exceptions import (
    PersonaNotFoundError,
    PersonaOwnershipError,
)
from personas.domain.repositories import PersonaRepository
from personas.models import Persona


def _model_to_entity(model: Persona) -> PersonaEntity:
    return PersonaEntity(
        id=model.id,
        user_id=model.user_id,
        name=model.name,
        description=model.description,
        public=model.public,
        image_path=model.image.name if model.image else None,
        created_at=model.created_at,
        pronouns=model.pronouns,
        timezone=model.timezone,
    )


class DjangoPersonaRepository(PersonaRepository):
    """Repository that persists personas through the Django ORM."""

    def list_for_user(
        self,
        *,
        user_id: int,
        limit: int | None = None,
        offset: int = 0,
    ) -> Iterable[PersonaEntity]:
        queryset = (
            Persona.objects.filter(user_id=user_id).select_related("user").order_by("-created_at")
        )
        if offset:
            start = offset
        else:
            start = 0
        if limit is not None:
            stop = start + limit
        else:
            stop = None
        if start or stop is not None:
            queryset = queryset[start:stop]
        for persona in queryset:
            yield _model_to_entity(persona)

    def get(self, *, persona_id: int, user_id: int | None = None) -> PersonaEntity:
        try:
            persona = Persona.objects.get(id=persona_id)
        except Persona.DoesNotExist as exc:
            raise PersonaNotFoundError(str(exc)) from exc
        if user_id is not None and persona.user_id != user_id:
            raise PersonaOwnershipError("Persona does not belong to the requested user.")
        return _model_to_entity(persona)

    @transaction.atomic
    def create(self, *, data: PersonaCreate) -> PersonaEntity:
        timezone_value = data.timezone or settings.TIME_ZONE
        if not is_supported_timezone(timezone_value):
            raise ValueError(f"Unsupported timezone: {timezone_value}")
        persona = Persona(
            user_id=data.user_id,
            name=data.name,
            description=data.description,
            public=data.public,
            pronouns=data.pronouns,
            timezone=timezone_value,
        )
        if data.image:
            persona.image.save(
                data.image.filename,
                ContentFile(data.image.content),
                save=False,
            )
        persona.save()
        return _model_to_entity(persona)

    @transaction.atomic
    def update(self, *, persona_id: int, user_id: int, data: PersonaUpdate) -> PersonaEntity:
        try:
            persona = Persona.objects.select_for_update().get(id=persona_id)
        except Persona.DoesNotExist as exc:
            raise PersonaNotFoundError(str(exc)) from exc
        if persona.user_id != user_id:
            raise PersonaOwnershipError("Persona does not belong to the requested user.")

        persona.name = data.name
        persona.description = data.description
        persona.public = data.public
        persona.pronouns = data.pronouns

        timezone_value = data.timezone or persona.timezone or settings.TIME_ZONE
        if not is_supported_timezone(timezone_value):
            raise ValueError(f"Unsupported timezone: {timezone_value}")
        persona.timezone = timezone_value

        update_fields = ["name", "description", "public", "pronouns", "timezone"]
        if data.remove_image:
            if persona.image:
                persona.image.delete(save=False)
            persona.image = None
            update_fields.append("image")
        elif data.image:
            persona.image.save(
                data.image.filename,
                ContentFile(data.image.content),
                save=False,
            )
            update_fields.append("image")

        persona.save(update_fields=update_fields)
        return _model_to_entity(persona)

    @transaction.atomic
    def delete(self, *, persona_id: int, user_id: int) -> None:
        try:
            persona = Persona.objects.select_for_update().get(id=persona_id)
        except Persona.DoesNotExist as exc:
            raise PersonaNotFoundError(str(exc)) from exc
        if persona.user_id != user_id:
            raise PersonaOwnershipError("Persona does not belong to the requested user.")
        persona.delete()

    def name_exists(
        self,
        *,
        user_id: int,
        name: str,
        exclude_persona_id: int | None = None,
    ) -> bool:
        queryset = Persona.objects.filter(user_id=user_id, name=name)
        if exclude_persona_id is not None:
            queryset = queryset.exclude(id=exclude_persona_id)
        return queryset.exists()

    def count_for_user(self, *, user_id: int) -> int:
        return Persona.objects.filter(user_id=user_id).count()
