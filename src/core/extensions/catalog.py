"""Utilities for describing the extension landscape for operators and tooling."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from core.configuration import ProjectSettings

from .discovery import ExtensionManifest, discover_entry_point_manifests, manifest_from_import_path


@dataclass(frozen=True, slots=True)
class SuppressedExtension:
    """Extension that was discovered or declared but ultimately disabled."""

    identifier: str
    reason: str
    sources: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "identifier": self.identifier,
            "reason": self.reason,
            "sources": list(self.sources),
        }


@dataclass(frozen=True, slots=True)
class ExtensionCatalog:
    """Structured summary of enabled, discovered, and disabled extensions."""

    declared: tuple[ExtensionManifest, ...]
    discovered: tuple[ExtensionManifest, ...]
    effective: tuple[ExtensionManifest, ...]
    disabled_tokens: tuple[str, ...]
    suppressed: tuple[SuppressedExtension, ...]
    unused_disable_tokens: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        def manifest_payload(manifest: ExtensionManifest) -> dict[str, Any]:
            return {
                "import_path": manifest.import_path,
                "label": manifest.label,
                "version": manifest.version,
                "summary": manifest.summary,
                "entry_point": manifest.entry_point,
                "package": manifest.package,
                "sources": list(manifest.sources),
                "metadata": dict(manifest.metadata),
            }

        return {
            "declared": [manifest_payload(manifest) for manifest in self.declared],
            "discovered": [manifest_payload(manifest) for manifest in self.discovered],
            "effective": [manifest_payload(manifest) for manifest in self.effective],
            "disabled_tokens": list(self.disabled_tokens),
            "suppressed": [entry.to_dict() for entry in self.suppressed],
            "unused_disable_tokens": list(self.unused_disable_tokens),
        }


def _resolve_declared(settings: ProjectSettings) -> tuple[ExtensionManifest, ...]:
    return tuple(manifest_from_import_path(path) for path in settings.extensions)


def _resolve_discovered(settings: ProjectSettings) -> tuple[ExtensionManifest, ...]:
    if not settings.extensions_autodiscover or not settings.extensions_entrypoint_group:
        return ()
    return tuple(discover_entry_point_manifests(settings.extensions_entrypoint_group))


def _disabled_reason(manifest: ExtensionManifest, tokens: dict[str, str]) -> tuple[str, str] | None:
    def _match(value: str | None, description: str) -> tuple[str, str] | None:
        if not value:
            return None
        token = tokens.get(value.lower())
        if token is None:
            return None
        return token, f"Disabled via {description} token '{token}'"

    for value, description in (
        (manifest.import_path, "import path"),
        (manifest.label, "label"),
        (manifest.entry_point, "entry point"),
    ):
        match = _match(value, description)
        if match:
            return match
    return None


def _suppressed_extensions(
    *,
    declared: Iterable[ExtensionManifest],
    discovered: Iterable[ExtensionManifest],
    effective: Iterable[ExtensionManifest],
    tokens: tuple[str, ...],
) -> tuple[tuple[SuppressedExtension, ...], tuple[str, ...]]:
    token_map = {token.lower(): token for token in tokens}
    matched_tokens: set[str] = set()
    effective_paths = {manifest.import_path for manifest in effective}
    suppressed: dict[str, SuppressedExtension] = {}

    for manifest in (*declared, *discovered):
        if manifest.import_path in effective_paths:
            continue
        reason_info = _disabled_reason(manifest, token_map)
        if reason_info is None:
            continue
        token, reason = reason_info
        matched_tokens.add(token)
        suppressed[manifest.import_path] = SuppressedExtension(
            identifier=manifest.import_path,
            reason=reason,
            sources=manifest.sources,
        )

    unused_tokens = tuple(token for token in tokens if token not in matched_tokens)
    return tuple(suppressed.values()), unused_tokens


def build_catalog(settings: ProjectSettings) -> ExtensionCatalog:
    """Return a comprehensive catalog for the provided project settings."""

    declared = _resolve_declared(settings)
    discovered = _resolve_discovered(settings)
    effective = tuple(settings.active_extensions())
    tokens = tuple(settings.extensions_disable)
    suppressed, unused_tokens = _suppressed_extensions(
        declared=declared,
        discovered=discovered,
        effective=effective,
        tokens=tokens,
    )

    return ExtensionCatalog(
        declared=declared,
        discovered=discovered,
        effective=effective,
        disabled_tokens=tokens,
        suppressed=suppressed,
        unused_disable_tokens=unused_tokens,
    )


__all__ = [
    "ExtensionCatalog",
    "SuppressedExtension",
    "build_catalog",
]

