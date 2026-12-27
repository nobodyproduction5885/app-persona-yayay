"""Tests for collectives health probes."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from collectives.health import CollectivesHealthConfig, check_membership_audit_freshness
from collectives.models import (
    Collective,
    CollectiveMembership,
    CollectiveMembershipAudit,
)

User = get_user_model()


@pytest.mark.django_db
def test_check_membership_audit_freshness_returns_degraded_when_no_audits() -> None:
    # Ensure clean state - no audits from previous tests
    CollectiveMembershipAudit.objects.all().delete()
    
    collective = Collective.objects.create(name="Health", description="Health")
    User.objects.create_user("actor", "actor@example.com", "password")
    CollectiveMembership.objects.create(
        collective=collective,
        user=User.objects.create_user("member", "member@example.com", "password"),
        role="member",
    )

    status = check_membership_audit_freshness(CollectivesHealthConfig(audit_max_age_minutes=5))
    assert status.status == "degraded"
    assert status.detail is not None
    assert "no membership audits" in status.detail


@pytest.mark.django_db
def test_check_membership_audit_freshness_returns_ok_when_no_memberships() -> None:
    # Ensure clean state - no memberships or audits
    CollectiveMembership.objects.all().delete()
    CollectiveMembershipAudit.objects.all().delete()
    
    status = check_membership_audit_freshness(CollectivesHealthConfig(audit_max_age_minutes=5))
    assert status.status == "ok"
    assert status.detail is not None
    assert "no memberships to audit" in status.detail


@pytest.mark.django_db
def test_check_membership_audit_freshness_recognises_recent_audit() -> None:
    collective = Collective.objects.create(name="Recent", description="Recent")
    actor = User.objects.create_user("actor2", "actor2@example.com", "password")
    member = User.objects.create_user("member2", "member2@example.com", "password")
    CollectiveMembership.objects.create(collective=collective, user=member, role="member")
    audit = CollectiveMembershipAudit.objects.create(
        collective=collective,
        member=member,
        actor=actor,
        action=CollectiveMembershipAudit.ACTION_ADDED,
    )
    audit.created_at = timezone.now()
    audit.save(update_fields=["created_at"])

    status = check_membership_audit_freshness(CollectivesHealthConfig(audit_max_age_minutes=30))
    assert status.status == "ok"
    assert status.detail is not None
    assert "recent=1" in status.detail


@pytest.mark.django_db
def test_check_membership_audit_freshness_detects_stale_audit() -> None:
    CollectiveMembershipAudit.objects.all().delete()
    collective = Collective.objects.create(name="Stale", description="Stale")
    actor = User.objects.create_user("actor3", "actor3@example.com", "password")
    member = User.objects.create_user("member3", "member3@example.com", "password")
    CollectiveMembership.objects.create(collective=collective, user=member, role="member")
    audit = CollectiveMembershipAudit.objects.create(
        collective=collective,
        member=member,
        actor=actor,
        action=CollectiveMembershipAudit.ACTION_ADDED,
    )
    stale_time = timezone.now() - timedelta(minutes=120)
    CollectiveMembershipAudit.objects.filter(pk=audit.pk).update(created_at=stale_time)
    audit.refresh_from_db()
    assert audit.created_at <= timezone.now() - timedelta(minutes=119)
    threshold = timezone.now() - timedelta(minutes=30)
    assert (
        CollectiveMembershipAudit.objects.filter(
            collective=collective, created_at__gte=threshold
        ).count()
        == 0
    )

    status = check_membership_audit_freshness(CollectivesHealthConfig(audit_max_age_minutes=30))
    assert status.status == "degraded"
    assert status.detail is not None
    assert "recent=0" in status.detail
