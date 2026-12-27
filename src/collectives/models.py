"""Database models for the collectives application.

The collectives app models small, invite-only groups of users who collaborate on
persona journeys together. These helpers intentionally keep permission logic
close to the persistence layer so the view layer can remain thin and reuse the
same role checks across dashboards, feeds, and moderation tools.
"""

from uuid import uuid4

from django.conf import settings
from django.db import models


class Collective(models.Model):
    """Container describing a shared practice group or collective."""

    name = models.CharField(max_length=255, verbose_name="Collective Name")
    description = models.TextField(verbose_name="Description")
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through="CollectiveMembership",
        related_name="collectives",
        verbose_name="Members",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Created At")

    class Meta:
        verbose_name = "Collective"
        verbose_name_plural = "Collectives"
        ordering = ["name"]

    def __str__(self):
        """Return the display-friendly name for admin lists and logging."""

        return self.name

    def is_admin(self, user):
        """Return ``True`` if ``user`` holds the administrator role."""

        return self.collective_memberships.filter(user=user, role="admin").exists()

    def is_member(self, user):
        """Return ``True`` if ``user`` is enrolled in this collective."""

        return self.members.filter(pk=user.pk).exists()


class CollectiveMembership(models.Model):
    """Bridge table tying users to collectives along with their assigned role."""

    ROLE_CHOICES = [
        ("admin", "Administrator"),
        ("moderator", "Moderator"),
        ("member", "Member"),
    ]

    ROLE_VALUES = tuple(choice for choice, _ in ROLE_CHOICES)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="collective_memberships"
    )
    collective = models.ForeignKey(
        Collective, on_delete=models.CASCADE, related_name="collective_memberships"
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default="member")
    date_joined = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "collective")
        verbose_name = "Collective Membership"
        verbose_name_plural = "Collective Memberships"

    def __str__(self):
        """Return a verbose identifier combining user, collective, and role."""

        return f"{self.user.username} - {self.collective.name} ({self.get_role_display()})"

    @classmethod
    def is_valid_role(cls, role: str) -> bool:
        """Return ``True`` when ``role`` maps to a configured membership role."""

        return role in cls.ROLE_VALUES


def _generate_request_id() -> str:
    """Return a random UUID string for audit correlation."""

    return str(uuid4())


class CollectiveMembershipAudit(models.Model):
    """Immutable record describing how collective membership state changed."""

    ACTION_ADDED = "added"
    ACTION_ROLE_CHANGED = "role_changed"
    ACTION_REMOVED = "removed"

    ACTION_CHOICES = [
        (ACTION_ADDED, "Added"),
        (ACTION_ROLE_CHANGED, "Role Changed"),
        (ACTION_REMOVED, "Removed"),
    ]

    collective = models.ForeignKey(
        Collective,
        on_delete=models.CASCADE,
        related_name="membership_audits",
    )
    member = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="collective_membership_audits",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="collective_membership_actions",
    )
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    old_role = models.CharField(
        max_length=20,
        choices=CollectiveMembership.ROLE_CHOICES,
        null=True,
        blank=True,
    )
    new_role = models.CharField(
        max_length=20,
        choices=CollectiveMembership.ROLE_CHOICES,
        null=True,
        blank=True,
    )
    metadata = models.JSONField(default=dict, blank=True)
    request_id = models.CharField(max_length=36, default=_generate_request_id, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Collective Membership Audit"
        verbose_name_plural = "Collective Membership Audits"
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        """Return a human-readable snapshot describing the audit event."""

        actor = getattr(self.actor, "username", "system")
        return (
            f"[{self.created_at:%Y-%m-%d %H:%M:%S}] {actor} "
            f"{self.action} {self.member.username} in {self.collective.name}"
        )
