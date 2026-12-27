"""Application service façade for persona use cases."""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil
from time import perf_counter
from collections.abc import Iterator, Sequence
from typing import overload

from personas.application.use_cases import (
    CountPersonasForUser,
    CreatePersona,
    DeletePersona,
    GetPersona,
    ListPersonasForUser,
    UpdatePersona,
)
from personas.domain.entities import Persona, PersonaCreate, PersonaUpdate
from personas.domain.repositories import PersonaRepository
from personas.observability import (
    record_persona_created,
    record_persona_deleted,
    record_persona_updated,
)


@dataclass(frozen=True, slots=True)
class PersonaPaginator:
    """Lightweight pagination metadata for persona listings."""

    total: int
    page_size: int

    @property
    def count(self) -> int:
        return self.total

    @property
    def num_pages(self) -> int:
        if self.page_size <= 0:
            return 1
        if self.total == 0:
            return 1
        return ceil(self.total / self.page_size)

    @property
    def page_range(self) -> range:
        return range(1, self.num_pages + 1)


@dataclass(frozen=True, slots=True)
class PersonaPage(Sequence[Persona]):
    """Page of personas with metadata mirroring Django's paginator."""

    items: list[Persona]
    paginator: PersonaPaginator
    page_number: int

    def __iter__(self) -> Iterator[Persona]:
        return iter(self.items)

    def __len__(self) -> int:
        return len(self.items)

    @overload
    def __getitem__(self, index: int) -> Persona:  # pragma: no cover - typing helper
        ...

    @overload
    def __getitem__(self, index: slice[int, int, int]) -> list[Persona]:  # pragma: no cover - typing helper
        ...

    def __getitem__(self, index: int | slice[int, int, int]) -> Persona | list[Persona]:
        return self.items[index]

    @property
    def object_list(self) -> list[Persona]:
        return self.items

    @property
    def number(self) -> int:
        return self.page_number

    @property
    def has_previous(self) -> bool:
        return self.page_number > 1

    @property
    def previous_page_number(self) -> int | None:
        if not self.has_previous:
            return None
        return self.page_number - 1

    @property
    def has_next(self) -> bool:
        return self.page_number < self.paginator.num_pages

    @property
    def next_page_number(self) -> int | None:
        if not self.has_next:
            return None
        return self.page_number + 1


class PersonaService:
    """Convenience façade bundling persona use cases."""

    __slots__ = (
        "_repository",
        "_list",
        "_get",
        "_create",
        "_update",
        "_delete",
        "_count",
    )

    DEFAULT_PAGE_SIZE = 5

    def __init__(self, repository: PersonaRepository) -> None:
        self._repository = repository
        self._list = ListPersonasForUser(repository)
        self._get = GetPersona(repository)
        self._create = CreatePersona(repository)
        self._update = UpdatePersona(repository)
        self._delete = DeletePersona(repository)
        self._count = CountPersonasForUser(repository)

    @property
    def repository(self) -> PersonaRepository:
        return self._repository

    def list_for_user(
        self,
        *,
        user_id: int,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[Persona]:
        return self._list.execute(user_id=user_id, limit=limit, offset=offset)

    def paginate_for_user(
        self,
        *,
        user_id: int,
        page: int = 1,
        page_size: int | None = None,
    ) -> PersonaPage:
        if page_size is None:
            size = self.DEFAULT_PAGE_SIZE
        else:
            size = page_size
        if size <= 0:
            raise ValueError("page_size must be greater than zero")

        total = self._count.execute(user_id=user_id)
        paginator = PersonaPaginator(total=total, page_size=size)

        num_pages = paginator.num_pages
        if num_pages <= 0:
            num_pages = 1
        page_number = max(1, min(page, num_pages))

        offset = (page_number - 1) * size
        items = self._list.execute(user_id=user_id, limit=size, offset=offset)
        return PersonaPage(items=items, paginator=paginator, page_number=page_number)

    def get_persona(self, *, persona_id: int, user_id: int | None = None) -> Persona:
        return self._get.execute(persona_id=persona_id, user_id=user_id)

    def create_persona(self, *, data: PersonaCreate) -> Persona:
        start = perf_counter()
        persona = self._create.execute(data=data)
        elapsed_ms = (perf_counter() - start) * 1000.0
        record_persona_created(
            persona_id=persona.id,
            user_id=persona.user_id,
            elapsed_ms=elapsed_ms,
        )
        return persona

    def update_persona(
        self,
        *,
        persona_id: int,
        user_id: int,
        data: PersonaUpdate,
    ) -> Persona:
        start = perf_counter()
        persona = self._update.execute(persona_id=persona_id, user_id=user_id, data=data)
        elapsed_ms = (perf_counter() - start) * 1000.0
        record_persona_updated(
            persona_id=persona.id,
            user_id=persona.user_id,
            elapsed_ms=elapsed_ms,
        )
        return persona

    def delete_persona(self, *, persona_id: int, user_id: int) -> None:
        start = perf_counter()
        self._delete.execute(persona_id=persona_id, user_id=user_id)
        elapsed_ms = (perf_counter() - start) * 1000.0
        record_persona_deleted(
            persona_id=persona_id,
            user_id=user_id,
            elapsed_ms=elapsed_ms,
        )

    def count_for_user(self, *, user_id: int) -> int:
        return self._count.execute(user_id=user_id)
