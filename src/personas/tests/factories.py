"""Test doubles supporting persona clean architecture tests."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from django.conf import settings

from core.timezones import is_supported_timezone
from personas.domain.entities import Persona, PersonaCreate, PersonaUpdate
from personas.domain.exceptions import (
    PersonaNotFoundError,
    PersonaOwnershipError,
)
from personas.domain.repositories import PersonaRepository


@dataclass(slots=True)
class _StoredPersona:
    entity: Persona


class FakePersonaRepository(PersonaRepository):
    """In-memory repository for isolating use case behaviour."""

    def __init__(self) -> None:
        self._personas: dict[int, _StoredPersona] = {}
        self._next_id = 1

    def list_for_user(
        self,
        *,
        user_id: int,
        limit: int | None = None,
        offset: int = 0,
    ) -> Iterable[Persona]:
        personas = [
            stored.entity for stored in self._personas.values() if stored.entity.user_id == user_id
        ]
        personas.sort(key=lambda p: p.created_at, reverse=True)
        if offset:
            personas = personas[offset:]
        if limit is not None:
            personas = personas[:limit]
        return list(personas)

    def get(self, *, persona_id: int, user_id: int | None = None) -> Persona:
        stored = self._personas.get(persona_id)
        if stored is None:
            raise PersonaNotFoundError(f"Persona {persona_id} not found")
        if user_id is not None and stored.entity.user_id != user_id:
            raise PersonaOwnershipError("Persona does not belong to the requested user.")
        return stored.entity

    def create(self, *, data: PersonaCreate) -> Persona:
        image_path = data.image.filename if data.image else None
        timezone_value = data.timezone or settings.TIME_ZONE
        if not is_supported_timezone(timezone_value):
            raise ValueError(f"Unsupported timezone: {timezone_value}")
        persona = Persona(
            id=self._next_id,
            user_id=data.user_id,
            name=data.name,
            description=data.description,
            public=data.public,
            image_path=image_path,
            created_at=datetime.now(UTC),
            pronouns=data.pronouns,
            timezone=timezone_value,
        )
        self._personas[self._next_id] = _StoredPersona(entity=persona)
        self._next_id += 1
        return persona

    def update(self, *, persona_id: int, user_id: int, data: PersonaUpdate) -> Persona:
        stored = self._personas.get(persona_id)
        if stored is None:
            raise PersonaNotFoundError(f"Persona {persona_id} not found")
        if stored.entity.user_id != user_id:
            raise PersonaOwnershipError("Persona does not belong to the requested user.")
        image_path = stored.entity.image_path
        if data.remove_image:
            image_path = None
        elif data.image is not None:
            image_path = data.image.filename

        timezone_value = data.timezone or stored.entity.timezone or settings.TIME_ZONE
        if not is_supported_timezone(timezone_value):
            raise ValueError(f"Unsupported timezone: {timezone_value}")

        updated = replace(
            stored.entity,
            name=data.name,
            description=data.description,
            public=data.public,
            image_path=image_path,
            pronouns=data.pronouns,
            timezone=timezone_value,
        )
        self._personas[persona_id] = _StoredPersona(entity=updated)
        return updated

    def delete(self, *, persona_id: int, user_id: int) -> None:
        stored = self._personas.get(persona_id)
        if stored is None:
            raise PersonaNotFoundError(f"Persona {persona_id} not found")
        if stored.entity.user_id != user_id:
            raise PersonaOwnershipError("Persona does not belong to the requested user.")
        del self._personas[persona_id]

    def name_exists(
        self,
        *,
        user_id: int,
        name: str,
        exclude_persona_id: int | None = None,
    ) -> bool:
        for persona_id, stored in self._personas.items():
            if stored.entity.user_id != user_id:
                continue
            if exclude_persona_id is not None and persona_id == exclude_persona_id:
                continue
            if stored.entity.name == name:
                return True
        return False

    def count_for_user(self, *, user_id: int) -> int:
        return sum(1 for stored in self._personas.values() if stored.entity.user_id == user_id)
