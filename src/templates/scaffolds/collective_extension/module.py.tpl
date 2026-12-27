"""Collectives extension scaffold."""

from collectives.extensions import CollectiveExtension, CollectiveExtensionContext


class ${class_name}(CollectiveExtension):
    """Collectives extension scaffold."""
    key = ${key_literal}
    name = ${name_literal}
    description = ${description_literal}

    def setup_collective(self, context: CollectiveExtensionContext) -> None:
        services = context.services
        extension_context = context.extension
        # TODO(P3, 2d): Wire observability or service hooks for this extension.
        extension_context.events.emit(
            "collectives.extension.scaffolded",
            severity="info",
            payload={"key": self.key, "name": self.name},
        )
        _ = services  # Avoid unused-variable linting until behaviour is implemented.
