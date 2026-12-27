# File: social/models.py

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.urls import reverse
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _


class Social(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="%(class)s_user"
    )  # type: ignore
    content_type = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        limit_choices_to={
            "app_label__in": ["social", "personas", "content"]
        },  # Corrected app labels
    )  # type: ignore
    object_id = models.PositiveIntegerField()  # type: ignore
    content_object = GenericForeignKey("content_type", "object_id")
    created_at = models.DateTimeField(auto_now_add=True)  # type: ignore

    class Meta:
        abstract = True


class Follow(models.Model):
    follower = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="following"
    )  # type: ignore
    followed = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="followers", null=True, blank=True
    )  # type: ignore
    created_at = models.DateTimeField(auto_now_add=True)  # type: ignore

    class Meta:
        unique_together = ("follower", "followed")
        ordering = ["-created_at"]
        verbose_name = _("Follow")
        verbose_name_plural = _("Follows")

    def __str__(self):
        return f"{self.follower.username} follows {self.followed.username}"


class Like(Social):
    class Meta:
        unique_together = ("user", "content_type", "object_id")
        verbose_name = _("Like")
        verbose_name_plural = _("Likes")

    def __str__(self):
        return f"{self.user.username} likes {self.content_object}"


class Share(Social):
    class Meta:
        unique_together = ("user", "content_type", "object_id")
        verbose_name = _("Share")
        verbose_name_plural = _("Shares")

    def __str__(self):
        return f"{self.user.username} shared {self.content_object}"


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)  # type: ignore
    slug = models.SlugField(max_length=100, unique=True, blank=True)  # type: ignore
    tags = models.ManyToManyField("Tag", related_name="categories", blank=True)  # type: ignore

    class Meta:
        verbose_name_plural = _("Categories")

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
            while Category.objects.filter(slug=self.slug).exists():
                self.slug = (
                    f"{self.slug}-{Category.objects.filter(slug__startswith=self.slug).count()}"
                )
        super().save(*args, **kwargs)


class Tag(models.Model):
    name = models.CharField(max_length=20, unique=True)  # type: ignore
    slug = models.SlugField(max_length=20, unique=True, blank=True)  # type: ignore

    class Meta:
        verbose_name_plural = _("Tags")

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
            while Tag.objects.filter(slug=self.slug).exists():
                self.slug = f"{self.slug}-{Tag.objects.filter(slug__startswith=self.slug).count()}"
        super().save(*args, **kwargs)


class Notification(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )  # type: ignore
    message = models.TextField()  # type: ignore
    is_read = models.BooleanField(default=False)  # type: ignore
    created_at = models.DateTimeField(auto_now_add=True)  # type: ignore

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Notification")
        verbose_name_plural = _("Notifications")

    def __str__(self):
        return f"Notification for {self.user.username}: {self.message[:50]}"


class Post(models.Model):
    title = models.CharField(max_length=255, help_text=_("Title of the post"))  # type: ignore
    content = models.TextField(help_text=_("Content of the post"))  # type: ignore
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="posts",
        help_text=_("The user who created the post"),
    )  # type: ignore
    persona = models.ForeignKey(
        "personas.Persona", on_delete=models.SET_NULL, null=True, blank=True, related_name="posts"
    )  # type: ignore
    tags = models.ManyToManyField(Tag, related_name="posts", blank=True)  # type: ignore
    created_at = models.DateTimeField(
        auto_now_add=True, help_text=_("The date and time the post was created")
    )  # type: ignore
    updated_at = models.DateTimeField(
        auto_now=True, help_text=_("The date and time the post was last updated")
    )  # type: ignore
    is_active = models.BooleanField(default=True, help_text=_("Is the post currently active"))  # type: ignore

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Post")
        verbose_name_plural = _("Posts")

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("social:post_detail", kwargs={"pk": self.pk})


class Comment(Social):
    content = models.TextField(help_text=_("The content of the comment"))  # type: ignore

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Comment")
        verbose_name_plural = _("Comments")

    def __str__(self):
        return f"Comment by {self.user.username} on {self.content_object}"


class PostImage(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="images")  # type: ignore
    image = models.ImageField(upload_to="posts/images/", help_text=_("Image of the post"))

    class Meta:
        verbose_name = _("Post Image")
        verbose_name_plural = _("Post Images")

    def __str__(self):
        return f"Image for post {self.post.title}"
