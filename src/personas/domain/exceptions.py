"""Domain-specific exceptions for personas."""

from __future__ import annotations


class PersonaError(Exception):
    """Base class for persona domain exceptions."""


class PersonaNotFoundError(PersonaError):
    """Raised when a persona cannot be located."""


class PersonaNameConflictError(PersonaError):
    """Raised when attempting to create or update a persona with a duplicate name."""


class PersonaOwnershipError(PersonaError):
    """Raised when a persona operation violates ownership constraints."""
