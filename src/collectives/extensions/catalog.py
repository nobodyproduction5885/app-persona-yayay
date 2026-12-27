"""Catalog helpers summarising collectives extension state."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass

from core.extensions.discovery import ExtensionManifest

from .registry import CollectiveExtensionHandle, get_collective_extension_handles

if False:  # pragma: no cover - typing helper
    from core.configuration import ProjectSettings


@dataclass(slots=True)
class CollectiveExtensionRecord:
    """Describe an extension for catalog rendering."""

    key: str
    name: str
    version: str
    description: str
    import_path: str
    sources: tuple[str, ...]
    status: str


@dataclass(slots=True)
class CollectiveExtensionCatalog:
    """Aggregate loaded and configured collectives extensions."""

    loaded: tuple[CollectiveExtensionRecord, ...]
    configured: tuple[CollectiveExtensionRecord, ...]
    disabled: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "loaded": [asdict(record) for record in self.loaded],
            "configured": [asdict(record) for record in self.configured],
            "disabled": list(self.disabled),
        }


_DEF_STATUS_LOADED = "loaded"
_DEF_STATUS_CONFIGURED = "configured"


def _record_from_handle(handle: CollectiveExtensionHandle) -> CollectiveExtensionRecord:
    manifest = handle.manifest
    return CollectiveExtensionRecord(
        key=handle.key,
        name=handle.name,
        version=handle.version,
        description=handle.description,
        import_path=manifest.import_path,
        sources=tuple(manifest.sources),
        status=_DEF_STATUS_LOADED,
    )


def _record_from_manifest(manifest: ExtensionManifest) -> CollectiveExtensionRecord:
    return CollectiveExtensionRecord(
        key=manifest.label,
        name=manifest.label,
        version="unknown",
        description="configured collectives extension",
        import_path=manifest.import_path,
        sources=tuple(manifest.sources),
        status=_DEF_STATUS_CONFIGURED,
    )


def build_collective_catalog(
    settings_profile: ProjectSettings,
    *,
    handles: Iterable[CollectiveExtensionHandle] | None = None,
) -> CollectiveExtensionCatalog:
    """Return a catalog describing collectives extension state."""

    manifests = settings_profile.active_collective_extensions()
    manifest_map = {manifest.import_path: manifest for manifest in manifests}
    handles = tuple(handles or get_collective_extension_handles())

    loaded_records = tuple(_record_from_handle(handle) for handle in handles)
    loaded_paths = {handle.manifest.import_path for handle in handles}

    configured_records = tuple(
        _record_from_manifest(manifest)
        for path, manifest in manifest_map.items()
        if path not in loaded_paths
    )

    disabled = tuple(settings_profile.collectives_extensions_disable)

    return CollectiveExtensionCatalog(
        loaded=loaded_records,
        configured=configured_records,
        disabled=disabled,
    )
