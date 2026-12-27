"""Domain entities for personas."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from core.timezones import get_timezone_label


@dataclass(frozen=True, slots=True)
class Persona:
    """Immutable view of a persona at the domain level."""

    id: int
    user_id: int
    name: str
    description: str
    public: bool
    image_path: str | None
    created_at: datetime
    pronouns: str | None
    timezone: str

    @property
    def timezone_label(self) -> str:
        """Human-readable timezone description for templates and APIs."""

        return get_timezone_label(self.timezone)


@dataclass(frozen=True, slots=True)
class PersonaImage:
    """Binary payload for persona avatar uploads."""

    filename: str
    content: bytes
    content_type: str | None = None


@dataclass(frozen=True, slots=True)
class PersonaCreate:
    """Command object representing persona creation data."""

    user_id: int
    name: str
    description: str
    public: bool
    image: PersonaImage | None = None
    pronouns: str | None = None
    timezone: str | None = None


@dataclass(frozen=True, slots=True)
class PersonaUpdate:
    """Command object representing persona update data."""

    name: str
    description: str
    public: bool
    image: PersonaImage | None = None
    remove_image: bool = False
    pronouns: str | None = None
    timezone: str | None = None
