"""Stable contract registry for extension-provided capabilities."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from threading import RLock


@dataclass(frozen=True, slots=True)
class ExtensionContract:
    """Descriptor describing a stable integration contract exposed by an extension."""

    name: str
    version: str
    summary: str
    input_schema: Mapping[str, object]
    output_schema: Mapping[str, object]
    capabilities: tuple[str, ...] = ()
    owner: str | None = None
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "version": self.version,
            "summary": self.summary,
            "input_schema": dict(self.input_schema),
            "output_schema": dict(self.output_schema),
            "capabilities": list(self.capabilities),
            "owner": self.owner,
            "notes": list(self.notes),
        }


@dataclass(frozen=True, slots=True)
class ContractHandle:
    """Internal representation of a registered contract."""

    extension_key: str
    import_path: str
    contract: ExtensionContract

    def to_dict(self) -> dict[str, object]:
        payload = self.contract.to_dict()
        payload.update(
            {
                "extension_key": self.extension_key,
                "import_path": self.import_path,
            }
        )
        return payload


_CONTRACTS: dict[tuple[str, str], ContractHandle] = {}
_CONTRACT_LOCK = RLock()


def register_contract(
    *,
    extension_key: str,
    import_path: str,
    contract: ExtensionContract,
    replace: bool = False,
) -> ContractHandle:
    """Register a contract for an extension, optionally replacing an existing entry."""

    identifier = (extension_key, contract.name)
    handle = ContractHandle(extension_key=extension_key, import_path=import_path, contract=contract)
    with _CONTRACT_LOCK:
        if not replace and identifier in _CONTRACTS:
            raise ValueError(
                f"Contract '{contract.name}' already registered for extension '{extension_key}'"
            )
        _CONTRACTS[identifier] = handle
    return handle


def iter_contracts() -> tuple[ContractHandle, ...]:
    """Return an immutable snapshot of registered contract handles."""

    with _CONTRACT_LOCK:
        return tuple(_CONTRACTS.values())


def contracts_for_extension(extension_key: str) -> tuple[ContractHandle, ...]:
    """Return contracts filtered to a specific extension key."""

    with _CONTRACT_LOCK:
        return tuple(handle for handle in _CONTRACTS.values() if handle.extension_key == extension_key)


def clear_contracts() -> None:
    """Remove all registered contracts (primarily for testing)."""

    with _CONTRACT_LOCK:
        _CONTRACTS.clear()


__all__ = [
    "ExtensionContract",
    "ContractHandle",
    "register_contract",
    "iter_contracts",
    "contracts_for_extension",
    "clear_contracts",
]
