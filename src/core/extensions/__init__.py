"""Extension bootstrap utilities."""

from .base import BaseExtension, ExtensionContext
from .catalog import ExtensionCatalog, SuppressedExtension, build_catalog
from .contracts import (
    ContractHandle,
    ExtensionContract,
    clear_contracts,
    contracts_for_extension,
    iter_contracts,
    register_contract,
)
from .discovery import (
    ExtensionManifest,
    clear_entry_point_cache,
    discover_entry_point_manifests,
    manifest_from_import_path,
)
from .registry import (
    bootstrap_extensions,
    clear_registry,
    ExtensionHandle,
    get_extension_handles,
    get_extensions,
    load_extensions,
    register_extension,
)

__all__ = [
    "BaseExtension",
    "ExtensionContext",
    "ExtensionCatalog",
    "ContractHandle",
    "ExtensionManifest",
    "ExtensionContract",
    "SuppressedExtension",
    "ExtensionHandle",
    "build_catalog",
    "bootstrap_extensions",
    "clear_contracts",
    "clear_entry_point_cache",
    "clear_registry",
    "contracts_for_extension",
    "discover_entry_point_manifests",
    "get_extension_handles",
    "get_extensions",
    "iter_contracts",
    "manifest_from_import_path",
    "load_extensions",
    "register_contract",
    "register_extension",
]
