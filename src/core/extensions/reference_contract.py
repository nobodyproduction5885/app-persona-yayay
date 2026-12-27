"""Reference extension demonstrating contract registration."""

from __future__ import annotations

from core.extensions.base import BaseExtension, ExtensionContext
from core.extensions.contracts import ExtensionContract, register_contract


class ReferenceContractExtension(BaseExtension):
    """Registers a sample contract to illustrate extension connector patterns."""

    key = "reference.contract"
    name = "Reference Contract Extension"
    version = "1.0.0"
    description = "Publishes a sample persona preference sync contract for automation demos."

    def setup(self, context: ExtensionContext) -> None:
        contract = ExtensionContract(
            name="persona.preference.sync",
            version="2025.03",
            summary="Synchronise persona preference payloads to downstream services.",
            input_schema={
                "type": "object",
                "required": ["persona_id", "preferences"],
                "properties": {
                    "persona_id": {"type": "integer"},
                    "preferences": {
                        "type": "object",
                        "additionalProperties": {"type": "string"},
                    },
                    "requested_by": {"type": "string"},
                },
            },
            output_schema={
                "type": "object",
                "required": ["status", "trace_id"],
                "properties": {
                    "status": {"enum": ["accepted", "rejected"]},
                    "trace_id": {"type": "string"},
                    "message": {"type": "string"},
                },
            },
            capabilities=("webhook", "idempotent"),
            owner="observability-team",
            notes=(
                "Reference contract used in documentation to illustrate automation hooks.",
            ),
        )
        register_contract(
            extension_key=self.key,
            import_path=f"{self.__class__.__module__}.{self.__class__.__name__}",
            contract=contract,
            replace=True,
        )
        context.events.emit(
            "extension.contract.registered",
            severity="info",
            payload={
                "extension": self.key,
                "contract": contract.name,
                "version": contract.version,
            },
        )
