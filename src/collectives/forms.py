"""Forms for creating and managing collectives."""

from django import forms

from .models import Collective, CollectiveMembership


class CollectiveForm(forms.ModelForm):
    """Collective metadata form shared between create and update flows."""

    class Meta:
        model = Collective
        fields = ["name", "description"]


class CollectiveMembershipForm(forms.ModelForm):
    """Allow administrators to adjust membership roles in management screens."""

    class Meta:
        model = CollectiveMembership
        fields = ["user", "role"]
        widgets = {
            "user": forms.HiddenInput(),
        }

    # TODO(P3, 2d): Surface read-only indicators for system-managed roles once
    # automated onboarding assigns moderators based on persona achievements.
    # (Tracked in TASKLIST.md: TK-20250310-013.)

    def __init__(self, *args, **kwargs):
        """
        Initialize the membership form and disable editing of the role
        when the role is considered system‑managed. Currently, any
        membership with the ``admin`` role is treated as system‑managed.
        """
        super().__init__(*args, **kwargs)
        # If this is an existing membership and the role is 'admin',
        # disable the role field to prevent accidental edits.
        instance = getattr(self, "instance", None)
        if instance and getattr(instance, "role", None) == "admin":
            self.fields["role"].disabled = True
            self.fields["role"].help_text = (
                "This role is system‑managed and cannot be changed."
            )
