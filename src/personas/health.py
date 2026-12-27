"""Persona-specific health probes."""

from __future__ import annotations

import time
from collections.abc import Iterable

from django.db.models import QuerySet

from core.health import ComponentStatus
from core.timezones import is_supported_timezone
from personas.models import Persona

_SAMPLE_LIMIT = 50


def _iter_persona_timezones(limit: int = _SAMPLE_LIMIT) -> Iterable[str | None]:
    queryset: QuerySet[Persona] = Persona.objects.all().only("timezone")
    yield from queryset.values_list("timezone", flat=True)[:limit]


def check_persona_preferences(limit: int = _SAMPLE_LIMIT) -> ComponentStatus:
    """Ensure stored persona preferences remain valid."""

    start = time.perf_counter()
    invalid_timezones: set[str] = set()

    for timezone in _iter_persona_timezones(limit=limit):
        if not timezone:
            continue
        if not is_supported_timezone(timezone):
            invalid_timezones.add(timezone)

    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 3)
    if invalid_timezones:
        detail = "Invalid timezones: " + ", ".join(sorted(invalid_timezones))
        return ComponentStatus("degraded", elapsed_ms, detail=detail)
    return ComponentStatus("ok", elapsed_ms)


__all__ = ["check_persona_preferences"]

