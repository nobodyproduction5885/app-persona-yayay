"""Base classes and context objects for extension authors."""

from __future__ import annotations

from dataclasses import dataclass

from core.configuration import ProjectSettings
from core.observability import EventEmitter
from core.observability.metrics import MetricsState
from core.observability.tracing import TracingState


@dataclass(frozen=True, slots=True)
class ExtensionContext:
    """Runtime dependencies exposed to extensions when they load."""

    settings: ProjectSettings
    metrics: MetricsState
    tracing: TracingState
    events: EventEmitter


class BaseExtension:
    """Simple extension base class providing metadata helpers."""

    key: str = "core.extension"
    name: str = "Unnamed Extension"
    version: str = "0.0.0"
    description: str = ""

    def setup(self, context: ExtensionContext) -> None:  # pragma: no cover - default
        """Run extension initialisation logic."""

    def teardown(self) -> None:  # pragma: no cover - default hook
        """Optional hook allowing extensions to release resources on shutdown."""

    def __repr__(self) -> str:  # pragma: no cover - convenience only
        return f"<Extension {self.key} v{self.version}>"
