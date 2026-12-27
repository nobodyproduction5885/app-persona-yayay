"""Unit tests for persona application use cases."""

from __future__ import annotations

import pytest

from personas.application.use_cases import (
    CountPersonasForUser,
    CreatePersona,
    DeletePersona,
    GetPersona,
    ListPersonasForUser,
    UpdatePersona,
)
from personas.domain.entities import PersonaCreate, PersonaUpdate
from personas.domain.exceptions import (
    PersonaNameConflictError,
    PersonaOwnershipError,
)
from personas.tests.factories import FakePersonaRepository


def test_create_persona_enforces_uniqueness() -> None:
    repository = FakePersonaRepository()
    create = CreatePersona(repository)

    first = create.execute(
        data=PersonaCreate(
            user_id=1,
            name="Archivist",
            description="Curates knowledge",
            public=True,
            pronouns="They/Them",
            timezone="Europe/London",
        )
    )
    assert first.id == 1

    with pytest.raises(PersonaNameConflictError):
        create.execute(
            data=PersonaCreate(
                user_id=1,
                name="Archivist",
                description="Duplicate",
                public=True,
                timezone="UTC",
            )
        )


def test_update_persona_conflict_and_success() -> None:
    repository = FakePersonaRepository()
    create = CreatePersona(repository)
    update = UpdatePersona(repository)

    create.execute(
        data=PersonaCreate(
            user_id=1,
            name="Explorer",
            description="Finds insights",
            public=True,
            pronouns="He/Him",
            timezone="UTC",
        )
    )
    other = create.execute(
        data=PersonaCreate(
            user_id=1,
            name="Strategist",
            description="Plans paths",
            public=True,
            pronouns="She/Her",
            timezone="America/New_York",
        )
    )

    with pytest.raises(PersonaNameConflictError):
        update.execute(
            persona_id=other.id,
            user_id=1,
            data=PersonaUpdate(
                name="Explorer",
                description="Dup",
                public=True,
                timezone="UTC",
            ),
        )

    updated = update.execute(
        persona_id=other.id,
        user_id=1,
        data=PersonaUpdate(
            name="Strategist",
            description="Updated description",
            public=False,
            pronouns="She/They",
            timezone="Europe/Paris",
        ),
    )
    assert updated.description == "Updated description"
    assert not updated.public
    assert updated.pronouns == "She/They"
    assert updated.timezone == "Europe/Paris"


def test_list_filters_by_user() -> None:
    repository = FakePersonaRepository()
    create = CreatePersona(repository)
    list_use_case = ListPersonasForUser(repository)

    create.execute(
        data=PersonaCreate(
            user_id=1,
            name="Archivist",
            description="Curates knowledge",
            public=True,
        )
    )
    create.execute(
        data=PersonaCreate(
            user_id=2,
            name="Mentor",
            description="Guides",
            public=True,
        )
    )

    personas = list_use_case.execute(user_id=1)
    assert len(personas) == 1
    assert personas[0].name == "Archivist"


def test_list_supports_limit_and_offset() -> None:
    repository = FakePersonaRepository()
    create = CreatePersona(repository)
    list_use_case = ListPersonasForUser(repository)

    for index in range(1, 6):
        create.execute(
            data=PersonaCreate(
                user_id=1,
                name=f"Persona {index}",
                description=f"Description {index}",
                public=True,
            )
        )

    personas = list_use_case.execute(user_id=1, limit=2, offset=1)
    assert len(personas) == 2
    # Results are reverse chronological; ensure pagination respects offset order.
    assert personas[0].name == "Persona 4"
    assert personas[1].name == "Persona 3"


def test_get_persona_enforces_ownership() -> None:
    repository = FakePersonaRepository()
    create = CreatePersona(repository)
    get_use_case = GetPersona(repository)

    persona = create.execute(
        data=PersonaCreate(
            user_id=1,
            name="Archivist",
            description="Curates knowledge",
            public=True,
        )
    )

    with pytest.raises(PersonaOwnershipError):
        get_use_case.execute(persona_id=persona.id, user_id=2)


def test_delete_persona_requires_owner() -> None:
    repository = FakePersonaRepository()
    create = CreatePersona(repository)
    delete = DeletePersona(repository)

    persona = create.execute(
        data=PersonaCreate(
            user_id=1,
            name="Archivist",
            description="Curates knowledge",
            public=True,
        )
    )

    with pytest.raises(PersonaOwnershipError):
        delete.execute(persona_id=persona.id, user_id=2)

    delete.execute(persona_id=persona.id, user_id=1)
    assert repository.list_for_user(user_id=1) == []


def test_count_personas_for_user() -> None:
    repository = FakePersonaRepository()
    create = CreatePersona(repository)
    count = CountPersonasForUser(repository)

    assert count.execute(user_id=1) == 0

    create.execute(
        data=PersonaCreate(
            user_id=1,
            name="Archivist",
            description="Curates knowledge",
            public=True,
        )
    )
    create.execute(
        data=PersonaCreate(
            user_id=2,
            name="Mentor",
            description="Guides",
            public=True,
        )
    )

    assert count.execute(user_id=1) == 1
