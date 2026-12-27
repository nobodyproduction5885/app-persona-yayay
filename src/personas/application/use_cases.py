"""Application use cases for persona workflows."""

from __future__ import annotations

from collections.abc import Iterable

from personas.domain.entities import Persona, PersonaCreate, PersonaUpdate
from personas.domain.exceptions import (
    PersonaNameConflictError,
    PersonaNotFoundError,
    PersonaOwnershipError,
)
from personas.domain.repositories import PersonaRepository


class ListPersonasForUser:
    """Return personas owned by the authenticated user."""

    def __init__(self, repository: PersonaRepository) -> None:
        self._repository = repository

    def execute(
        self,
        *,
        user_id: int,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[Persona]:
        personas: Iterable[Persona] = self._repository.list_for_user(
            user_id=user_id,
            limit=limit,
            offset=offset,
        )
        return list(personas)


class GetPersona:
    """Fetch a single persona, enforcing ownership when provided."""

    def __init__(self, repository: PersonaRepository) -> None:
        self._repository = repository

    def execute(self, *, persona_id: int, user_id: int | None = None) -> Persona:
        try:
            return self._repository.get(persona_id=persona_id, user_id=user_id)
        except PersonaNotFoundError:
            raise


class CreatePersona:
    """Create a persona after enforcing uniqueness constraints."""

    def __init__(self, repository: PersonaRepository) -> None:
        self._repository = repository

    def execute(self, *, data: PersonaCreate) -> Persona:
        if self._repository.name_exists(user_id=data.user_id, name=data.name):
            raise PersonaNameConflictError("Persona name must be unique per user.")
        return self._repository.create(data=data)


class UpdatePersona:
    """Update persona attributes with ownership and uniqueness checks."""

    def __init__(self, repository: PersonaRepository) -> None:
        self._repository = repository

    def execute(self, *, persona_id: int, user_id: int, data: PersonaUpdate) -> Persona:
        if self._repository.name_exists(
            user_id=user_id, name=data.name, exclude_persona_id=persona_id
        ):
            raise PersonaNameConflictError("Persona name must be unique per user.")
        try:
            return self._repository.update(persona_id=persona_id, user_id=user_id, data=data)
        except (PersonaNotFoundError, PersonaOwnershipError):
            raise


class DeletePersona:
    """Delete a persona owned by the provided user."""

    def __init__(self, repository: PersonaRepository) -> None:
        self._repository = repository

    def execute(self, *, persona_id: int, user_id: int) -> None:
        try:
            self._repository.delete(persona_id=persona_id, user_id=user_id)
        except (PersonaNotFoundError, PersonaOwnershipError):
            raise


class CountPersonasForUser:
    """Return the total persona count for a user."""

    def __init__(self, repository: PersonaRepository) -> None:
        self._repository = repository

    def execute(self, *, user_id: int) -> int:
        return self._repository.count_for_user(user_id=user_id)
