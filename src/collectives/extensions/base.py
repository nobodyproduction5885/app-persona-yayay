"""Base classes for collectives extensions."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from core.extensions.base import BaseExtension, ExtensionContext

from ..services import MembershipChangeResult


@dataclass(frozen=True, slots=True)
class CollectiveServices:
    """Expose membership operations to extensions in a safe, typed bundle."""

    add_member: Callable[..., MembershipChangeResult]
    change_member_role: Callable[..., MembershipChangeResult]
    remove_member: Callable[..., MembershipChangeResult]


@dataclass(frozen=True, slots=True)
class CollectiveExtensionContext:
    """Context object passed to collectives extensions during setup."""

    extension: ExtensionContext
    services: CollectiveServices


class CollectiveExtension(BaseExtension):
    """Specialised extension base class for collectives plugins."""

    key = "collectives.extension"
    name = "Collectives Extension"
    version = "0.0.0"
    description = "Collectives extension hook"

    def setup_collective(self, context: CollectiveExtensionContext) -> None:  # pragma: no cover - default hook
        """Run collectives-specific initialisation after the base setup hook."""

    def teardown_collective(self) -> None:  # pragma: no cover - default hook
        """Reverse actions performed during :meth:`setup_collective`."""
