# File: prompts/models.py
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from content.models import PersonaChat
from social.models import Category

User = get_user_model()


def get_category_choices():
    """Return `(code, name)` tuples for available social categories."""

    return [(category.code, category.name) for category in Category.objects.all()]


class Prompt(models.Model):
    personas = models.ManyToManyField(
        "personas.Persona",
        related_name="prompts",
        help_text=_("Personas that have engaged with this prompt."),
        blank=True,
    )

    PROMPT_TYPES = [
        ("user_achievement", "User Achievement"),
        ("general", "General"),
        ("bonus", "Bonus"),
        ("cognition", "Cognition"),
        ("mastery", "Mastery"),
        ("communication", "Communication"),
        ("versatility", "Versatility"),
        ("discipline", "Discipline"),
        ("research", "Research"),
    ]

    type = models.CharField(
        max_length=20,
        choices=PROMPT_TYPES,
        default="general",
        help_text=_("Defines the social type of the prompt."),
    )
    related_skills = models.ManyToManyField(
        "leveling.Skill",
        blank=True,
        related_name="prompts",
        help_text=_("Skills related to the prompt."),
    )
    is_forkable = models.BooleanField(
        default=True, help_text=_("Indicates if the prompt can be forked or copied.")
    )
    is_leveling = models.BooleanField(
        default=False, help_text=_("Indicates if the prompt is associated with leveling.")
    )
    engagement_type = models.CharField(
        max_length=20, help_text=_("Describes the nature of engagement the prompt entails.")
    )
    content_link = models.ForeignKey(
        PersonaChat,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        help_text=_("Links the prompt to specific persona content."),
    )
    author = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="prompts",
        help_text=_("The user who authored the prompt."),
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        help_text=_("Categorizes the prompt for structured social."),
    )
    text = models.TextField(help_text=_("The textual content of the prompt."))
    rating = models.IntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        help_text=_("Rates the prompt from 1 (lowest) to 5 (highest)."),
    )
    created_at = models.DateTimeField(
        auto_now_add=True, help_text=_("Records the creation time of the prompt.")
    )
    is_public = models.BooleanField(
        default=True, help_text=_("Indicates if the prompt is publicly accessible.")
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Prompt")
        verbose_name_plural = _("Prompts")

    def __str__(self):
        return f"{self.text[:50]}..."

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # Optionally, log the action
        # logging.info(f"Prompt saved with ID: {self.pk} by user: {self.author.username}")

    def get_absolute_url(self):
        return reverse("prompts:prompt_detail", args=[str(self.id)])

    def clean(self):
        super().clean()
        if not (1 <= self.rating <= 5):
            raise ValidationError(_("Rating must be between 1 and 5."))

    @property
    def is_active(self):
        return self.is_public and self.created_at <= timezone.now()
