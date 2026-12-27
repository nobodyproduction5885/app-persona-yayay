"""Registry for collectives extensions."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from importlib import import_module

from core.extensions.base import ExtensionContext
from core.extensions.discovery import ExtensionManifest

from .base import CollectiveExtension, CollectiveExtensionContext, CollectiveServices

__all__ = [
    "CollectiveExtensionHandle",
    "CollectiveExtensionLoadError",
    "register_collective_extension",
    "load_collective_extensions",
    "get_collective_extension_handles",
    "clear_collective_extension_registry",
]


_LOGGER = logging.getLogger(__name__)


class CollectiveExtensionLoadError(RuntimeError):
    """Raised when a collectives extension cannot be loaded."""


@dataclass(slots=True)
class CollectiveExtensionHandle:
    """Container describing a registered collectives extension."""

    manifest: ExtensionManifest
    instance: CollectiveExtension
    context: CollectiveExtensionContext

    @property
    def key(self) -> str:
        return self.instance.key

    @property
    def name(self) -> str:
        return self.instance.name

    @property
    def version(self) -> str:
        return self.instance.version

    @property
    def description(self) -> str:
        return self.instance.description


_REGISTRY: dict[str, CollectiveExtensionHandle] = {}
_ORDER: list[str] = []


def _resolve_extension(path: str) -> type[CollectiveExtension]:
    try:
        module_name, class_name = path.rsplit(".", 1)
    except ValueError as exc:  # pragma: no cover - defensive guard
        raise CollectiveExtensionLoadError(f"Invalid collectives extension path '{path}'") from exc

    module = import_module(module_name)
    extension_cls = getattr(module, class_name, None)
    if extension_cls is None:
        raise CollectiveExtensionLoadError(
            f"Extension class '{class_name}' not found in '{module_name}'"
        )
    if not issubclass(extension_cls, CollectiveExtension):
        raise CollectiveExtensionLoadError(
            f"{extension_cls!r} does not inherit from CollectiveExtension"
        )
    return extension_cls


def register_collective_extension(
    manifest: ExtensionManifest,
    extension_context: ExtensionContext,
    services: CollectiveServices,
) -> CollectiveExtensionHandle:
    """Instantiate and register a collectives extension."""

    extension_cls = _resolve_extension(manifest.import_path)
    extension = extension_cls()

    if extension.key in _REGISTRY:
        raise CollectiveExtensionLoadError(
            f"Collectives extension '{extension.key}' already registered"
        )

    collective_context = CollectiveExtensionContext(
        extension=extension_context,
        services=services,
    )

    extension.setup(extension_context)
    extension.setup_collective(collective_context)

    handle = CollectiveExtensionHandle(
        manifest=manifest,
        instance=extension,
        context=collective_context,
    )
    _REGISTRY[handle.key] = handle
    _ORDER.append(handle.key)
    return handle


def load_collective_extensions(
    manifests: Iterable[ExtensionManifest],
    extension_context: ExtensionContext,
    services: CollectiveServices,
) -> tuple[CollectiveExtensionHandle, ...]:
    """Load the supplied manifests into the registry."""

    handles: list[CollectiveExtensionHandle] = []
    for manifest in manifests:
        try:
            handles.append(
                register_collective_extension(manifest, extension_context, services)
            )
        except CollectiveExtensionLoadError:
            _LOGGER.exception("Failed to load collectives extension '%s'", manifest.import_path)
    return tuple(handles)


def get_collective_extension_handles() -> tuple[CollectiveExtensionHandle, ...]:
    """Return registered collectives extensions in load order."""

    return tuple(_REGISTRY[key] for key in _ORDER)


def clear_collective_extension_registry() -> None:
    """Reset the registry and call teardown hooks."""

    for handle in _REGISTRY.values():
        try:
            handle.instance.teardown_collective()
        except Exception:  # pragma: no cover - defensive best-effort cleanup
            _LOGGER.exception(
                "collectives.extensions: teardown_collective failed for %s", handle.key
            )
        try:
            handle.instance.teardown()
        except Exception:  # pragma: no cover - defensive best-effort cleanup
            _LOGGER.exception(
                "collectives.extensions: teardown failed for %s", handle.key
            )
    _REGISTRY.clear()
    _ORDER.clear()
