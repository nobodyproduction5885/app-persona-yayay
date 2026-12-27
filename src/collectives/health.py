"""Collectives-specific health probes and registration helpers."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from core.health import ComponentStatus, HealthProbe, register_health_probe

from .models import CollectiveMembership, CollectiveMembershipAudit

__all__ = [
    "CollectivesHealthConfig",
    "register_collectives_health_probe",
    "check_membership_audit_freshness",
]


_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class CollectivesHealthConfig:
    """Runtime configuration derived from Django settings for collectives health."""

    audit_max_age_minutes: int = 60

    @classmethod
    def from_settings(cls, django_settings: object) -> CollectivesHealthConfig:
        minutes = getattr(
            django_settings,
            "COLLECTIVES_AUDIT_MAX_AGE_MINUTES",
            getattr(django_settings, "collectives_audit_max_age_minutes", 60),
        )
        try:
            raw = int(minutes)
        except (TypeError, ValueError):  # pragma: no cover - defensive guard
            _LOGGER.warning(
                "collectives.health: invalid COLLECTIVES_AUDIT_MAX_AGE_MINUTES=%r; defaulting to 60",
                minutes,
            )
            raw = 60
        return cls(audit_max_age_minutes=max(raw, 1))


def _elapsed_ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 3)


def check_membership_audit_freshness(config: CollectivesHealthConfig | None = None) -> ComponentStatus:
    """Ensure membership audits are flowing at the expected cadence."""

    start = time.perf_counter()
    config = config or CollectivesHealthConfig.from_settings(settings)
    threshold = timezone.now() - timedelta(minutes=config.audit_max_age_minutes)

    membership_total = CollectiveMembership.objects.count()
    
    # If no memberships exist, there's nothing to audit
    if membership_total == 0:
        return ComponentStatus("ok", _elapsed_ms(start), detail="no memberships to audit")

    latest = (
        CollectiveMembershipAudit.objects.only("created_at")
        .order_by("-created_at")
        .values_list("created_at", flat=True)
        .first()
    )
    if latest is None:
        detail = f"no membership audits recorded yet (memberships={membership_total})"
        return ComponentStatus("degraded", _elapsed_ms(start), detail=detail)

    age = timezone.now() - latest
    audits_recent = (
        CollectiveMembershipAudit.objects.filter(created_at__gte=threshold).count()
    )

    detail = (
        f"latest audit age={age.total_seconds():.0f}s recent={audits_recent} "
        f"memberships={membership_total}"
    )

    if latest < threshold:
        return ComponentStatus("degraded", _elapsed_ms(start), detail=detail)

    if audits_recent == 0:
        return ComponentStatus("degraded", _elapsed_ms(start), detail=detail + " (no recent audits)")

    return ComponentStatus("ok", _elapsed_ms(start), detail=detail)


def register_collectives_health_probe(config: CollectivesHealthConfig | None = None) -> None:
    """Register the collectives audit freshness probe with the global registry."""

    probe_config = config or CollectivesHealthConfig.from_settings(settings)

    def _probe() -> ComponentStatus:
        return check_membership_audit_freshness(probe_config)

    register_health_probe(
        HealthProbe(
            name="collectives.audit",
            check=_probe,
            critical=False,
            tags=("collectives", "membership", "audit"),
        ),
        replace=True,
    )
