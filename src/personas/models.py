"""Persona models representing curated identities for users."""

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from core.timezones import TIMEZONE_CHOICES


class Persona(models.Model):
    """A curated identity that aggregates leveling, metrics, and social context."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="personas"
    )
    name = models.CharField(max_length=50)
    description = models.TextField()
    public = models.BooleanField(default=False)
    pronouns = models.CharField(
        max_length=50,
        blank=True,
        null=True,
        help_text=_("Optional pronoun set such as she/her or they/them."),
        verbose_name=_("Pronouns"),
    )
    timezone = models.CharField(
        max_length=64,
        choices=TIMEZONE_CHOICES,
        default=settings.TIME_ZONE,
        help_text=_("Primary timezone used for scheduling and availability."),
        verbose_name=_("Timezone"),
    )
    image = models.ImageField(
        upload_to="persona_images/", blank=True, null=True, verbose_name=_("Avatar Image")
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "name"], name="unique_persona_name_per_user")
        ]
        ordering = ["-created_at"]
        verbose_name = _("Persona")
        verbose_name_plural = _("Personas")

    def __str__(self):
        """Return the persona's display name."""

        return self.name


# TODO(P3, 5d): Capture additional localisation preferences (e.g., language,
# working hours) when the onboarding questionnaire is expanded further.
# (Tracked in TASKLIST.md: TK-20250310-021.)
