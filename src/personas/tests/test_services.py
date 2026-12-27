"""Tests for the persona application service façade."""

from __future__ import annotations

import pytest

from personas.application.services import PersonaService
from personas.domain.entities import PersonaCreate
from personas.tests.factories import FakePersonaRepository


def _create_personas(service: PersonaService, *, user_id: int, count: int) -> None:
    for index in range(count):
        service.create_persona(
            data=PersonaCreate(
                user_id=user_id,
                name=f"Persona {index}",
                description=f"Description {index}",
                public=True,
            )
        )


def test_paginate_for_user_returns_expected_page() -> None:
    repository = FakePersonaRepository()
    service = PersonaService(repository)
    _create_personas(service, user_id=1, count=6)

    page = service.paginate_for_user(user_id=1, page=2, page_size=5)

    assert page.number == 2
    assert page.paginator.num_pages == 2
    assert list(page)[0].name == "Persona 0"
    assert page.has_previous is True
    assert page.previous_page_number == 1
    assert page.has_next is False
    assert page.next_page_number is None


def test_paginate_for_user_clamps_to_last_page() -> None:
    repository = FakePersonaRepository()
    service = PersonaService(repository)
    _create_personas(service, user_id=1, count=3)

    page = service.paginate_for_user(user_id=1, page=10, page_size=2)

    assert page.number == 2
    assert page.paginator.num_pages == 2
    assert len(page) == 1


def test_paginate_for_user_requires_positive_page_size() -> None:
    repository = FakePersonaRepository()
    service = PersonaService(repository)

    with pytest.raises(ValueError):
        service.paginate_for_user(user_id=1, page=1, page_size=0)


def test_create_persona_persists_pronouns_and_timezone() -> None:
    repository = FakePersonaRepository()
    service = PersonaService(repository)

    persona = service.create_persona(
        data=PersonaCreate(
            user_id=1,
            name="Archivist",
            description="Curates knowledge",
            public=True,
            pronouns="They/Them",
            timezone="Europe/Berlin",
        )
    )

    assert persona.pronouns == "They/Them"
    assert persona.timezone == "Europe/Berlin"
    assert "Europe" in persona.timezone_label
