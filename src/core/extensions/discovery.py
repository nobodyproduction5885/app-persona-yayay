"""Extension discovery helpers and manifest types."""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import cache
from importlib import metadata
from types import MappingProxyType
from collections.abc import Iterable, Mapping, Sequence
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from importlib.metadata import EntryPoints

__all__ = [
    "ExtensionManifest",
    "manifest_from_import_path",
    "discover_entry_point_manifests",
    "clear_entry_point_cache",
]


def _freeze_mapping(payload: Mapping[str, str] | None = None) -> Mapping[str, str]:
    """Return an immutable mapping for manifest metadata."""

    if not payload:
        return MappingProxyType({})
    return MappingProxyType(dict(payload))


@dataclass(frozen=True, slots=True)
class ExtensionManifest:
    """Describes where an extension can be imported from and its metadata."""

    import_path: str
    label: str
    version: str | None
    summary: str | None
    entry_point: str | None
    package: str | None
    sources: tuple[str, ...]
    metadata: Mapping[str, str]

    def merged_with(self, other: ExtensionManifest) -> ExtensionManifest:
        """Combine metadata with another manifest describing the same import path."""

        if self.import_path != other.import_path:
            msg = (
                "Cannot merge manifests with different import paths: "
                f"{self.import_path!r} vs {other.import_path!r}"
            )
            raise ValueError(msg)

        merged_sources = tuple(dict.fromkeys((*other.sources, *self.sources)))
        merged_metadata = dict(other.metadata)
        merged_metadata.update(self.metadata)

        return ExtensionManifest(
            import_path=self.import_path,
            label=self.label or other.label,
            version=self.version or other.version,
            summary=self.summary or other.summary,
            entry_point=self.entry_point or other.entry_point,
            package=self.package or other.package,
            sources=merged_sources,
            metadata=_freeze_mapping(merged_metadata),
        )

    def with_sources(self, sources: Sequence[str]) -> ExtensionManifest:
        """Return a new manifest including the provided source identifiers."""

        if not sources:
            return self
        merged = tuple(dict.fromkeys((*self.sources, *sources)))
        if merged == self.sources:
            return self
        return replace(self, sources=merged)


def manifest_from_import_path(import_path: str, *, label: str | None = None) -> ExtensionManifest:
    """Create a manifest for a statically configured extension."""

    dotted = import_path.strip()
    if not dotted:
        raise ValueError("Extension import path cannot be empty")

    canonical_label = label or dotted.rsplit(".", 1)[-1]
    return ExtensionManifest(
        import_path=dotted,
        label=canonical_label,
        version=None,
        summary=None,
        entry_point=None,
        package=None,
        sources=("settings",),
        metadata=_freeze_mapping({}),
    )


def _iter_entry_points(group: str) -> tuple[Any, ...]:
    """Return entry points for the given group supporting Python's evolving API."""

    entries = metadata.entry_points()
    selected: Iterable[Any]
    if hasattr(entries, "select"):
        selected = cast("EntryPoints", entries).select(group=group)
    elif isinstance(entries, Mapping):
        selected = entries.get(group, ())
    else:  # pragma: no cover - defensive fallback for older behaviours
        selected = (ep for ep in entries if getattr(ep, "group", None) == group)
    return tuple(selected)


def _manifest_from_entry_point(group: str, entry_point: Any) -> ExtensionManifest | None:
    """Translate an importlib entry point into a manifest."""

    module = getattr(entry_point, "module", None)
    attr = getattr(entry_point, "attr", None)
    if module is None:
        value = getattr(entry_point, "value", "")
        module, _, remainder = value.partition(":")
        attr = remainder or None

    module = (module or "").strip()
    if not module:
        return None

    import_path = module
    if attr:
        import_path = f"{module}.{attr}".strip(".")

    label = getattr(entry_point, "name", None) or import_path.rsplit(".", 1)[-1]

    distribution = getattr(entry_point, "dist", None)
    package: str | None = None
    version: str | None = None
    summary: str | None = None
    metadata_payload: dict[str, str] = {"entry_point_group": group, "entry_point": label}

    if distribution is not None:
        distribution_metadata = getattr(distribution, "metadata", None)
        if distribution_metadata is not None:
            getter = getattr(distribution_metadata, "get", None)
            if callable(getter):
                package = getter("Name") or getattr(distribution, "name", None)
                summary = getter("Summary")
                homepage = getter("Home-page")
                if homepage:
                    metadata_payload["homepage"] = homepage
            else:  # pragma: no cover - defensive fallback
                package = getattr(distribution_metadata, "get", lambda key: None)("Name")
                summary = getattr(distribution_metadata, "get", lambda key: None)("Summary")
        version = getattr(distribution, "version", None)

    if package:
        metadata_payload["package"] = package

    return ExtensionManifest(
        import_path=import_path,
        label=label,
        version=version,
        summary=summary,
        entry_point=label,
        package=package,
        sources=("entry_point",),
        metadata=_freeze_mapping(metadata_payload),
    )


@cache
def _cached_entry_point_manifests(group: str) -> tuple[ExtensionManifest, ...]:
    manifests: list[ExtensionManifest] = []
    for entry_point in _iter_entry_points(group):
        manifest = _manifest_from_entry_point(group, entry_point)
        if manifest is None:
            continue
        manifests.append(manifest)
    manifests.sort(key=lambda manifest: (manifest.label.lower(), manifest.import_path))
    return tuple(manifests)


def discover_entry_point_manifests(group: str) -> list[ExtensionManifest]:
    """Return manifests discovered via the specified entry-point group."""

    if not group:
        return []
    return list(_cached_entry_point_manifests(group))


def clear_entry_point_cache() -> None:
    """Clear the cached entry-point manifests (useful for tests)."""

    _cached_entry_point_manifests.cache_clear()
