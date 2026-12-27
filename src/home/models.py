"""Models powering the home experience and persona-driven feeds."""

from datetime import datetime
from typing import TYPE_CHECKING

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils.text import slugify

from personas.models import Persona

if TYPE_CHECKING:
    from django.contrib.auth.models import User


class HomePageContent(models.Model):
    """Rich content block rendered on the authenticated home dashboard."""

    STATUS_CHOICES = [("draft", "Draft"), ("published", "Published")]

    title = models.CharField(max_length=200)  # type: ignore
    content = models.TextField()  # type: ignore
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="draft", db_index=True)  # type: ignore
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)  # type: ignore
    updated_at = models.DateTimeField(auto_now=True)  # type: ignore
    is_active = models.BooleanField(default=False)  # type: ignore

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Home Page Content"
        verbose_name_plural = "Home Page Contents"

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("home:home")


class LandingPage(models.Model):
    """CMS-style landing page for marketing routes."""

    title = models.CharField(max_length=200, help_text="Title for the landing page")  # type: ignore
    slug = models.SlugField(unique=True, blank=True, help_text="Slug for URL")  # type: ignore
    content = models.TextField(help_text="Main content for the landing page")  # type: ignore
    created_at = models.DateTimeField(
        auto_now_add=True, help_text="Date and time the page was created", db_index=True
    )  # type: ignore

    class Meta:
        verbose_name = "Landing Page"
        verbose_name_plural = "Landing Pages"

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        """Auto-generate a unique slug whenever one is missing."""

        if not self.slug:
            base_slug = slugify(self.title)
            slug = base_slug
            counter = 1
            while LandingPage.objects.filter(slug=slug).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)


class Feed(models.Model):
    """Abstract base representing a timestamped persona feed item."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="%(class)s_feeds"
    )  # type: ignore
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)  # type: ignore
    updated_at = models.DateTimeField(auto_now=True)  # type: ignore

    class Meta:
        abstract = True
        ordering = ["-created_at"]

    def __str__(self):
        return f"Feed item by {self.user.username}"


class PersonaFeed(Feed):
    """Feed entry highlighting persona updates or milestones."""

    persona = models.ForeignKey(Persona, on_delete=models.CASCADE, related_name="persona_feeds")  # type: ignore
    title = models.CharField(max_length=100)  # type: ignore

    def __str__(self):
        return f"{self.title} by {self.user.username}"

    def get_absolute_url(self):
        """Link to the persona detail page for deep dives."""

        return reverse("personas:persona_detail", args=[str(self.persona.id)])


class ChatFeed(Feed):
    """Feed entry surfacing recent chat conversations."""

    persona = models.ForeignKey(Persona, on_delete=models.CASCADE, related_name="chat_feeds")  # type: ignore
    title = models.CharField(max_length=100)  # type: ignore
    chat_content = models.TextField(null=True, blank=True)  # type: ignore

    def __str__(self):
        return f"{self.title} by {self.user.username}"

    def get_absolute_url(self):
        """Link back to the persona detail view."""

        return reverse("personas:persona_detail", args=[str(self.persona.id)])


class ImageFeed(Feed):
    """Feed entry for persona imagery."""

    persona = models.ForeignKey(Persona, on_delete=models.CASCADE, related_name="image_feeds")  # type: ignore
    title = models.CharField(max_length=100)  # type: ignore
    image = models.ImageField(upload_to="feed_images/", null=True, blank=True)

    def __str__(self):
        return f"{self.title} by {self.user.username}"

    def get_absolute_url(self):
        """Link back to the persona detail view."""

        return reverse("personas:persona_detail", args=[str(self.persona.id)])


class PromptsFeed(Feed):
    """Feed entry listing prompts shared with the community."""

    title = models.CharField(max_length=100)  # type: ignore
    prompt_text = models.TextField(null=True, blank=True)  # type: ignore

    def __str__(self):
        return f"{self.title} by {self.user.username}"

    def get_absolute_url(self):
        """Return the owner-scoped prompt-feed listing until a prompt relation exists."""

        return f"{reverse('home:feeds')}?type=prompts"
