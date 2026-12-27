"""Bootstrap helpers for collectives extensions."""

from __future__ import annotations

from typing import TYPE_CHECKING

from core.extensions.base import ExtensionContext
from core.observability import EventEmitter
from core.observability.metrics import MetricsState
from core.observability.tracing import TracingState

from ..services import add_member, change_member_role, remove_member
from .base import CollectiveServices
from .registry import CollectiveExtensionHandle, load_collective_extensions

if TYPE_CHECKING:  # pragma: no cover - typing helper only
    from core.configuration import ProjectSettings


__all__ = ["bootstrap_collective_extensions"]


def bootstrap_collective_extensions(
    settings_profile: ProjectSettings,
    metrics: MetricsState,
    tracing: TracingState,
    events: EventEmitter,
) -> tuple[CollectiveExtensionHandle, ...]:
    """Load collectives extensions defined in project settings."""

    manifests = settings_profile.active_collective_extensions()
    if not manifests:
        return ()

    context = ExtensionContext(
        settings=settings_profile,
        metrics=metrics,
        tracing=tracing,
        events=events,
    )
    services = CollectiveServices(
        add_member=add_member,
        change_member_role=change_member_role,
        remove_member=remove_member,
    )
    return load_collective_extensions(manifests, context, services)
