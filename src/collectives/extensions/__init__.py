"""Collectives extension scaffolding built atop the core extension system."""

from __future__ import annotations

from .base import CollectiveExtension, CollectiveExtensionContext, CollectiveServices
from .bootstrap import bootstrap_collective_extensions
from .catalog import CollectiveExtensionCatalog, build_collective_catalog
from .registry import (
    CollectiveExtensionHandle,
    CollectiveExtensionLoadError,
    clear_collective_extension_registry,
    get_collective_extension_handles,
)

__all__ = [
    "CollectiveExtension",
    "CollectiveExtensionContext",
    "CollectiveServices",
    "CollectiveExtensionHandle",
    "CollectiveExtensionLoadError",
    "bootstrap_collective_extensions",
    "clear_collective_extension_registry",
    "get_collective_extension_handles",
    "CollectiveExtensionCatalog",
    "build_collective_catalog",
]
