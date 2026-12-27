"""Service helpers for collective membership management."""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Any

from django.contrib.auth.models import AbstractBaseUser
from django.db import transaction

from .models import Collective, CollectiveMembership, CollectiveMembershipAudit
from .observability import (
    record_membership_added,
    record_membership_removed,
    record_membership_role_changed,
)


@dataclass(slots=True)
class MembershipChangeResult:
    """Container capturing the membership and audit row produced by an operation."""

    membership: CollectiveMembership | None
    audit: CollectiveMembershipAudit | None


class MembershipServiceError(Exception):
    """Base error raised by the membership service helpers."""


class InvalidRoleError(MembershipServiceError):
    """Raised when a caller supplies a role outside ``CollectiveMembership`` choices."""

    def __init__(self, role: str) -> None:
        super().__init__(f"Invalid membership role: {role}")
        self.role = role


DEFAULT_ROLE = CollectiveMembership.ROLE_VALUES[-1]


def _build_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    return dict(metadata or {})


def _validate_role(role: str) -> None:
    if not CollectiveMembership.is_valid_role(role):
        raise InvalidRoleError(role)


@transaction.atomic
def add_member(
    *,
    collective: Collective,
    member: AbstractBaseUser,
    actor: AbstractBaseUser | None,
    role: str = DEFAULT_ROLE,
    metadata: dict[str, Any] | None = None,
) -> MembershipChangeResult:
    """Create a membership and record an audit event.

    When the member already belongs to the collective the existing membership is
    returned without emitting duplicate audits. Callers should pre-check and
    handle idempotency as needed.
    """

    start = perf_counter()
    outcome = "error"
    audit: CollectiveMembershipAudit | None = None
    membership: CollectiveMembership | None = None
    try:
        _validate_role(role)
        membership, created = CollectiveMembership.objects.get_or_create(
            collective=collective,
            user=member,
            defaults={"role": role},
        )
        if created:
            audit = CollectiveMembershipAudit.objects.create(
                collective=collective,
                member=member,
                actor=actor,
                action=CollectiveMembershipAudit.ACTION_ADDED,
                old_role=None,
                new_role=role,
                metadata=_build_metadata(metadata),
            )
            outcome = "success"
        else:
            outcome = "noop"
        return MembershipChangeResult(membership=membership, audit=audit)
    finally:
        elapsed_ms = (perf_counter() - start) * 1000
        record_membership_added(
            collective_id=collective.id,
            member_id=getattr(member, "id", None),
            actor_id=getattr(actor, "id", None),
            elapsed_ms=elapsed_ms,
            outcome=outcome,
        )


@transaction.atomic
def change_member_role(
    *,
    membership: CollectiveMembership,
    actor: AbstractBaseUser | None,
    new_role: str,
    metadata: dict[str, Any] | None = None,
) -> MembershipChangeResult:
    """Update the member's role and append an audit entry."""

    start = perf_counter()
    outcome = "error"
    audit: CollectiveMembershipAudit | None = None
    old_role = membership.role
    try:
        _validate_role(new_role)
        if old_role == new_role:
            outcome = "noop"
            return MembershipChangeResult(membership=membership, audit=None)

        membership.role = new_role
        membership.save(update_fields=["role"])
        audit = CollectiveMembershipAudit.objects.create(
            collective=membership.collective,
            member=membership.user,
            actor=actor,
            action=CollectiveMembershipAudit.ACTION_ROLE_CHANGED,
            old_role=old_role,
            new_role=new_role,
            metadata=_build_metadata(metadata),
        )
        outcome = "success"
        return MembershipChangeResult(membership=membership, audit=audit)
    finally:
        elapsed_ms = (perf_counter() - start) * 1000
        record_membership_role_changed(
            collective_id=membership.collective.id,
            member_id=membership.user.id,
            actor_id=getattr(actor, "id", None),
            elapsed_ms=elapsed_ms,
            outcome=outcome,
        )


@transaction.atomic
def remove_member(
    *,
    membership: CollectiveMembership,
    actor: AbstractBaseUser | None,
    metadata: dict[str, Any] | None = None,
) -> MembershipChangeResult:
    """Delete the membership and capture the removal in the audit log."""

    start = perf_counter()
    collective = membership.collective
    member = membership.user
    role = membership.role
    outcome = "error"
    try:
        membership.delete()
        audit = CollectiveMembershipAudit.objects.create(
            collective=collective,
            member=member,
            actor=actor,
            action=CollectiveMembershipAudit.ACTION_REMOVED,
            old_role=role,
            new_role=None,
            metadata=_build_metadata(metadata),
        )
        outcome = "success"
        return MembershipChangeResult(membership=None, audit=audit)
    finally:
        elapsed_ms = (perf_counter() - start) * 1000
        record_membership_removed(
            collective_id=collective.id,
            member_id=member.id,
            actor_id=getattr(actor, "id", None),
            elapsed_ms=elapsed_ms,
            outcome=outcome,
        )
