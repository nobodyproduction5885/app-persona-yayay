"""Canonical timezone utilities shared across forms and domain logic."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Final
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings

# Curated list covers major population centres across regions to balance usability
# with inclusivity. Additional zones can be appended as needed without breaking
# existing data.
_BASE_TIMEZONES: Final[tuple[str, ...]] = (
    "UTC",
    "Africa/Cairo",
    "Africa/Johannesburg",
    "America/Chicago",
    "America/Denver",
    "America/Los_Angeles",
    "America/Mexico_City",
    "America/New_York",
    "America/Santiago",
    "America/Sao_Paulo",
    "Asia/Dubai",
    "Asia/Ho_Chi_Minh",
    "Asia/Hong_Kong",
    "Asia/Jakarta",
    "Asia/Kolkata",
    "Asia/Singapore",
    "Asia/Tokyo",
    "Australia/Perth",
    "Australia/Sydney",
    "Europe/Berlin",
    "Europe/Istanbul",
    "Europe/London",
    "Europe/Madrid",
    "Europe/Paris",
    "Europe/Warsaw",
    "Pacific/Auckland",
)


def _ensure_timezone_population() -> set[str]:
    """Return the configured timezone identifiers including the project default."""

    configured = set(_BASE_TIMEZONES)
    default_tz = getattr(settings, "TIME_ZONE", "UTC")
    configured.add(default_tz)
    return configured


def _format_offset(offset: timedelta) -> str:
    total_seconds = int(offset.total_seconds())
    sign = "+" if total_seconds >= 0 else "-"
    total_seconds = abs(total_seconds)
    hours, remainder = divmod(total_seconds, 3600)
    minutes = remainder // 60
    return f"UTC{sign}{hours:02d}:{minutes:02d}"


def _humanise_timezone(identifier: str) -> str:
    try:
        now = datetime.now(UTC).astimezone(ZoneInfo(identifier))
    except ZoneInfoNotFoundError:
        return identifier.replace("_", " ")
    offset = now.utcoffset() or timedelta()
    offset_label = _format_offset(offset)
    name = identifier.replace("_", " ")
    return f"{offset_label} — {name}"


def _build_timezone_choices() -> list[tuple[str, str]]:
    choices: list[tuple[str, str]] = []
    for identifier in sorted(_ensure_timezone_population()):
        choices.append((identifier, _humanise_timezone(identifier)))
    return choices


TIMEZONE_CHOICES: Final[tuple[tuple[str, str], ...]] = tuple(_build_timezone_choices())
TIMEZONE_LOOKUP: Final[frozenset[str]] = frozenset(value for value, _label in TIMEZONE_CHOICES)


def is_supported_timezone(value: str | None) -> bool:
    """Return True when the provided timezone string is supported."""

    if value is None:
        return True
    if value in TIMEZONE_LOOKUP:
        return True
    try:
        ZoneInfo(value)
    except ZoneInfoNotFoundError:
        return False
    return True


def get_timezone_label(value: str | None) -> str:
    """Return a human-friendly label for a stored timezone."""

    if not value:
        return ""
    if value in TIMEZONE_LOOKUP:
        for identifier, label in TIMEZONE_CHOICES:
            if identifier == value:
                return label
    # Fallback to humanised string for any unforeseen stored value.
    return _humanise_timezone(value)


__all__ = ["TIMEZONE_CHOICES", "is_supported_timezone", "get_timezone_label"]
