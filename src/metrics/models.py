"""Metric tracking models for personas and their associated skills."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models import F
from django.utils.translation import gettext_lazy as _

from leveling.models import Skill
from personas.models import Persona


class PersonaMetrics(models.Model):
    """Aggregate point and sentiment stats for a ``Persona`` instance."""

    persona = models.OneToOneField(Persona, on_delete=models.CASCADE, related_name="metrics")
    social_count = models.PositiveIntegerField(default=0)
    achievement_points = models.PositiveIntegerField(default=0)
    total_points = models.IntegerField(default=0)
    total_attempts = models.IntegerField(default=0)
    highest_score = models.IntegerField(default=0)
    last_updated = models.DateTimeField(auto_now=True)
    average_rating = models.FloatField(
        default=0.0, validators=[MinValueValidator(0), MaxValueValidator(5)]
    )
    total_upvotes = models.PositiveIntegerField(default=0)
    total_downvotes = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name_plural = "Persona Metrics"

    def __str__(self):
        """Return a readable identifier for admin drop-downs."""

        return f"Metrics for {self.persona.name}"

    def update_metrics(self, points, upvote=False, downvote=False):
        """Apply a scoring event while safely tracking sentiment counters."""

        if points < 0:
            raise ValueError("Points cannot be negative.")
        with transaction.atomic():
            self.total_attempts = F("total_attempts") + 1
            self.total_points = F("total_points") + points
            self.highest_score = max(points, self.highest_score)
            if upvote:
                self.total_upvotes = F("total_upvotes") + 1
            if downvote:
                self.total_downvotes = F("total_downvotes") + 1
            self.save()
            self.refresh_from_db()

    def update_rating(self, new_rating):
        """Update ``average_rating`` using a rolling mean with the new score."""

        with transaction.atomic():
            total_votes = self.total_upvotes + self.total_downvotes
            self.average_rating = ((self.average_rating * total_votes) + new_rating) / (
                total_votes + 1
            )
            self.save()

    def increment_socials(self, count=1):
        """Increment social interactions by ``count`` and refresh derived fields."""

        self.social_count = F("social_count") + count
        self.save()
        self.refresh_from_db()


class Tier(models.Model):
    """Mapping between personas, skills, and the tier a persona has reached."""

    persona = models.ForeignKey(Persona, on_delete=models.CASCADE, related_name="tiers")
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name="tiers")
    level = models.PositiveSmallIntegerField(verbose_name=_("Tier Level"))

    def __str__(self):
        """Return a descriptive label mixing persona, skill, and tier."""

        return f"{self.persona.name} - {self.skill.name} - Tier {self.level}"


class Upvote(models.Model):
    """Record an upvote from a user for a given persona/skill combination."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="upvotes"
    )
    persona = models.ForeignKey(Persona, on_delete=models.CASCADE, related_name="upvotes")
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name="upvotes")

    def __str__(self):
        """Return a concise summary of who upvoted which skill."""

        return f"{self.user.username} upvoted {self.persona.name}'s {self.skill.name}"


class Rating(models.Model):
    """Store a five-point rating for a persona's skill display."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ratings"
    )
    persona = models.ForeignKey(Persona, on_delete=models.CASCADE, related_name="ratings")
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name="ratings")
    value = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)], verbose_name=_("Rating Value")
    )

    def __str__(self):
        """Return a short description of the rating event."""

        return (
            f"{self.user.username} rated {self.persona.name}'s {self.skill.name} as "
            f"{self.value} stars"
        )


# TODO(P2, 3d): Capture per-source attribution (web, mobile, API) for metrics
# updates so anomaly detection can flag suspicious spikes by channel. (Tracked in
# TASKLIST.md: TK-20250310-014.)
