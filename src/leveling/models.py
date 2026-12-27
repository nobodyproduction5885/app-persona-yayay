"""Leveling domain models for tracking persona experience progression."""

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Sum
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils.translation import gettext_lazy as _

# Avoid direct import to prevent circular dependency
# from personas.models import Persona


class Attribute(models.Model):
    """High-level capability that groups together related skills."""

    name = models.CharField(max_length=255, unique=True, verbose_name=_("Attribute Name"))
    description = models.TextField(verbose_name=_("Description of the attribute"))

    def __str__(self):
        """Return the attribute name for admin displays."""

        return self.name


class Skill(models.Model):
    """Specific skill nested beneath an ``Attribute``."""

    attribute = models.ForeignKey(
        Attribute,
        on_delete=models.CASCADE,
        related_name="skills",
        verbose_name=_("Associated Attribute"),
    )
    name = models.CharField(max_length=255, unique=True, verbose_name=_("Skill Name"))
    description = models.TextField(blank=True, verbose_name=_("Description of the skill"))

    def __str__(self):
        """Return a string combining the skill and its attribute."""

        return f"{self.name} ({self.attribute.name})"


class SkillLevel(models.Model):
    """Experience and level data tying a persona to a skill."""

    persona = models.ForeignKey(
        "personas.Persona",  # Use string reference to avoid circular import
        on_delete=models.CASCADE,
        related_name="persona_skills",
        verbose_name=_("Persona"),
    )
    skill = models.ForeignKey(
        Skill, on_delete=models.CASCADE, related_name="persona_skills", verbose_name=_("Skill")
    )
    experience_points = models.IntegerField(
        default=0, validators=[MinValueValidator(0)], verbose_name=_("Experience Points")
    )
    level = models.IntegerField(default=1, verbose_name=_("Skill Level"))

    def __str__(self):
        """Return a summary describing the persona's level for the skill."""

        return f"{self.persona.name} - {self.skill.name} - Level {self.level}"

    def add_experience(self, points):
        """Increment experience and promote the skill when thresholds are met."""

        self.experience_points += points
        required_points = 100 * self.level
        while self.experience_points >= required_points:
            self.level += 1
            self.experience_points -= required_points
            required_points = 100 * self.level
        self.save()


class AttributeLevel(models.Model):
    """Aggregate experience across all skills that roll up to an attribute."""

    persona = models.ForeignKey(
        "personas.Persona",  # Use string reference to avoid circular import
        on_delete=models.CASCADE,
        related_name="leveling_attributes",
        verbose_name=_("Persona"),
    )
    attribute = models.ForeignKey(
        Attribute,
        on_delete=models.CASCADE,
        related_name="persona_attributes",
        verbose_name=_("Attribute"),
    )
    total_points = models.IntegerField(
        default=0, validators=[MinValueValidator(0)], verbose_name=_("Aggregated Total Points")
    )

    class Meta:
        verbose_name = _("Attribute Level")
        verbose_name_plural = _("Attribute Levels")

    def __str__(self):
        """Return a label for admin usage summarising persona and attribute."""

        return f"{self.attribute.name} - {self.persona.name}"

    def update_total_points(self):
        """Recalculate ``total_points`` by summing child skill experience."""

        total = self.persona.persona_skills.filter(skill__attribute=self.attribute).aggregate(
            sum=Sum("experience_points")
        )["sum"]
        self.total_points = total or 0
        self.save()


@receiver(post_save, sender=SkillLevel)
def update_attribute_level(sender, instance, **kwargs):
    """Ensure attribute aggregates stay in sync after skill level changes."""

    attribute_level, created = AttributeLevel.objects.get_or_create(
        persona=instance.persona, attribute=instance.skill.attribute
    )
    attribute_level.update_total_points()


# TODO(P2, 3d): Support configurable experience thresholds per skill so live
# events can temporarily accelerate progression without code changes. (Tracked in
# TASKLIST.md: TK-20250310-015.)
