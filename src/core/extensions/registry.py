"""Extension registry and bootstrap helpers."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from importlib import import_module
from typing import Any

from core.configuration import ProjectSettings
from core.observability import EventEmitter
from core.observability.metrics import MetricsState
from core.observability.tracing import TracingState

from .base import BaseExtension, ExtensionContext
from .discovery import ExtensionManifest
from .telemetry import (
    bind_extension_context,
    extension_span,
    measure_bootstrap,
    observe_extension_result,
)


class ExtensionLoadError(RuntimeError):
    """Raised when an extension cannot be imported or registered."""


@dataclass(slots=True)
class ExtensionHandle:
    """Metadata describing a registered extension instance."""

    manifest: ExtensionManifest
    instance: BaseExtension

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


_REGISTRY: dict[str, ExtensionHandle] = {}
_ORDER: list[str] = []


def _resolve_class(path: str) -> type[BaseExtension]:
    try:
        module_name, class_name = path.rsplit(".", 1)
    except ValueError as exc:  # pragma: no cover - defensive
        raise ExtensionLoadError(f"Invalid extension path '{path}'") from exc
    module = import_module(module_name)
    extension_cls = getattr(module, class_name, None)
    if extension_cls is None:
        raise ExtensionLoadError(f"Extension class '{class_name}' not found in '{module_name}'")
    if not issubclass(extension_cls, BaseExtension):
        raise ExtensionLoadError(f"{extension_cls!r} does not inherit from BaseExtension")
    return extension_cls


def register_extension(manifest: ExtensionManifest, context: ExtensionContext) -> ExtensionHandle:
    """Instantiate and register an extension described by the given manifest."""

    extension_cls = _resolve_class(manifest.import_path)
    extension = extension_cls()
    handle = ExtensionHandle(manifest=manifest, instance=extension)

    if handle.key in _REGISTRY:
        raise ExtensionLoadError(f"Extension '{handle.key}' is already registered")

    elapsed = measure_bootstrap()
    event_payload: dict[str, Any] = {
        "import_path": manifest.import_path,
        "label": manifest.label,
        "sources": list(manifest.sources),
        "version": manifest.version,
    }
    events: EventEmitter | None = context.events

    with bind_extension_context(
        events, extension_key=handle.key, import_path=manifest.import_path
    ):
        if events is not None:
            events.emit(
                "extension.load.start",
                severity="info",
                payload=event_payload,
            )

        try:
            with extension_span(
                context.tracing,
                extension_key=handle.key,
                import_path=manifest.import_path,
            ):
                extension.setup(context)
        except Exception as exc:
            duration_seconds = elapsed()
            if context.metrics.enabled:
                observe_extension_result(
                    context.metrics,
                    extension_key=handle.key,
                    outcome="failure",
                    duration_seconds=duration_seconds,
                )
            if events is not None:
                failure_payload = dict(event_payload)
                failure_payload["duration_ms"] = round(duration_seconds * 1000, 3)
                failure_payload["error"] = str(exc)
                events.emit(
                    "extension.load.failure",
                    severity="error",
                    payload=failure_payload,
                )
            # Allow extensions to release partially initialised resources.
            try:
                extension.teardown()
            except Exception:  # pragma: no cover - teardown should never break bootstrap flow
                pass
            raise

        duration_seconds = elapsed()
        if context.metrics.enabled:
            observe_extension_result(
                context.metrics,
                extension_key=handle.key,
                outcome="success",
                duration_seconds=duration_seconds,
            )
        if events is not None:
            success_payload = dict(event_payload)
            success_payload["duration_ms"] = round(duration_seconds * 1000, 3)
            events.emit(
                "extension.load.success",
                severity="info",
                payload=success_payload,
            )

    _REGISTRY[handle.key] = handle
    _ORDER.append(handle.key)
    return handle


def load_extensions(
    manifests: Iterable[ExtensionManifest], context: ExtensionContext
) -> tuple[ExtensionHandle, ...]:
    """Import and register the given extension manifests."""

    loaded: list[ExtensionHandle] = []
    for manifest in manifests:
        loaded.append(register_extension(manifest, context))
    return tuple(loaded)


def bootstrap_extensions(
    settings: ProjectSettings,
    metrics: MetricsState,
    tracing: TracingState,
    events: EventEmitter,
) -> tuple[ExtensionHandle, ...]:
    """Load extensions defined by project settings."""

    context = ExtensionContext(settings=settings, metrics=metrics, tracing=tracing, events=events)
    return load_extensions(settings.active_extensions(), context)


def get_extension_handles() -> tuple[ExtensionHandle, ...]:
    """Return registered extension handles in load order."""

    return tuple(_REGISTRY[key] for key in _ORDER)


def get_extensions() -> tuple[BaseExtension, ...]:
    """Return registered extensions in load order."""

    return tuple(handle.instance for handle in get_extension_handles())


def clear_registry() -> None:
    """Reset the registry for testing."""

    for handle in _REGISTRY.values():
        handle.instance.teardown()
    _REGISTRY.clear()
    _ORDER.clear()
    try:
        from .contracts import clear_contracts

        clear_contracts()
    except Exception:  # pragma: no cover - defensive to avoid masking teardown errors
        pass
