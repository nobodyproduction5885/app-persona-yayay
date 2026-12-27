"""Repository interfaces for persona persistence."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol

from .entities import Persona, PersonaCreate, PersonaUpdate


class PersonaRepository(Protocol):
    """Contract for persona persistence operations."""

    def list_for_user(
        self,
        *,
        user_id: int,
        limit: int | None = None,
        offset: int = 0,
    ) -> Iterable[Persona]:
        """Return personas owned by a user ordered by recency."""

    def get(self, *, persona_id: int, user_id: int | None = None) -> Persona:
        """Fetch a persona by ID, optionally enforcing ownership."""

    def create(self, *, data: PersonaCreate) -> Persona:
        """Persist a new persona and return the stored entity."""

    def update(self, *, persona_id: int, user_id: int, data: PersonaUpdate) -> Persona:
        """Update an existing persona belonging to a user and return it."""

    def delete(self, *, persona_id: int, user_id: int) -> None:
        """Remove a persona belonging to a user."""

    def name_exists(
        self,
        *,
        user_id: int,
        name: str,
        exclude_persona_id: int | None = None,
    ) -> bool:
        """Return True if a persona with the given name exists for the user."""

    def count_for_user(self, *, user_id: int) -> int:
        """Return the total number of personas owned by the user."""
