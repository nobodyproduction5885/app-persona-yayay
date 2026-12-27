"""Service layer helpers for persona analytics and leaderboard aggregation."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime

from django.core.cache import cache
from django.utils import timezone

from personas.models import Persona

from .models import PersonaMetrics

# Versioned so deployments cannot reuse cached payloads that included private personas.
_LEADERBOARD_CACHE_KEY = "metrics:public_persona_leaderboard:v2:{limit}"
# Maximum number of entries that callers are allowed to request.
_MAX_LEADERBOARD_LIMIT = 50
# Default cache lifetime for leaderboard payloads (in seconds).
_DEFAULT_CACHE_TIMEOUT = 300


@dataclass(frozen=True)
class LeaderboardEntry:
    """A serializable snapshot of a persona's position on the leaderboard."""

    rank: int
    persona_id: int
    persona_name: str
    owner_username: str
    total_points: int
    achievement_points: int
    average_rating: float
    total_upvotes: int
    total_downvotes: int
    social_count: int

    def as_dict(self) -> dict[str, object]:
        """Convert the dataclass into a JSON-friendly dictionary."""

        return asdict(self)


@dataclass(frozen=True)
class LeaderboardPayload:
    """Container capturing leaderboard entries and their generation timestamp."""

    generated_at: datetime
    entries: tuple[LeaderboardEntry, ...]

    def as_dict(self) -> dict[str, object]:
        """Return a JSON-serialisable representation of the payload."""

        return {
            "generated_at": self.generated_at.isoformat(),
            "results": [entry.as_dict() for entry in self.entries],
        }


def _validate_limit(limit: int) -> int:
    """Coerce and validate caller-provided leaderboard size."""

    try:
        validated = int(limit)
    except (TypeError, ValueError) as exc:  # pragma: no cover - defensive guard
        raise ValueError("Leaderboard limit must be an integer.") from exc

    if not 1 <= validated <= _MAX_LEADERBOARD_LIMIT:
        raise ValueError(
            f"Leaderboard limit must be between 1 and {_MAX_LEADERBOARD_LIMIT} (got {limit!r})."
        )
    return validated


def compute_persona_leaderboard(
    limit: int = 5, cache_timeout: int = _DEFAULT_CACHE_TIMEOUT
) -> LeaderboardPayload:
    """Compute a leaderboard containing only deliberately public personas."""

    validated_limit = _validate_limit(limit)
    cache_key = _LEADERBOARD_CACHE_KEY.format(limit=validated_limit)

    cached_payload: LeaderboardPayload | None = cache.get(cache_key)
    if cached_payload is not None:
        return cached_payload

    queryset = (
        PersonaMetrics.objects.filter(persona__public=True)
        .select_related("persona", "persona__user")
        .order_by("-total_points", "-average_rating", "-social_count", "persona__name")
    )

    entries: list[LeaderboardEntry] = []
    for index, metrics in enumerate(queryset[:validated_limit], start=1):
        persona: Persona = metrics.persona
        entries.append(
            LeaderboardEntry(
                rank=index,
                persona_id=persona.id,
                persona_name=persona.name,
                owner_username=persona.user.get_username(),
                total_points=metrics.total_points,
                achievement_points=metrics.achievement_points,
                average_rating=round(float(metrics.average_rating or 0), 2),
                total_upvotes=metrics.total_upvotes,
                total_downvotes=metrics.total_downvotes,
                social_count=metrics.social_count,
            )
        )

    payload = LeaderboardPayload(generated_at=timezone.now(), entries=tuple(entries))
    cache.set(cache_key, payload, cache_timeout)
    return payload


def warm_persona_leaderboard_cache(
    limit: int = 5, cache_timeout: int = _DEFAULT_CACHE_TIMEOUT
) -> LeaderboardPayload:
    """Populate the leaderboard cache eagerly and return the computed payload."""

    payload = compute_persona_leaderboard(limit=limit, cache_timeout=cache_timeout)
    return payload


def clear_persona_leaderboard_cache(limit: int | None = None) -> None:
    """Invalidate cached leaderboard results for the provided limit or all known limits."""

    if limit is not None:
        validated = _validate_limit(limit)
        cache.delete(_LEADERBOARD_CACHE_KEY.format(limit=validated))
        return

    keys = [
        _LEADERBOARD_CACHE_KEY.format(limit=current_limit)
        for current_limit in range(1, _MAX_LEADERBOARD_LIMIT + 1)
    ]
    cache.delete_many(keys)
