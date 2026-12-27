"""Custom user model extended with profile and token economy fields."""

from decimal import Decimal

from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Primary identity for the platform with lightweight profile fields."""

    email = models.EmailField(unique=True)
    bio = models.TextField(blank=True)
    profile_picture = models.ImageField(upload_to="profiles/", blank=True, null=True)
    token_balance = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))

    def __str__(self):
        return self.get_display_name()

    def get_display_name(self):
        """Return a friendly display name favouring full name over username."""

        return self.get_full_name() or self.username
