"""Model forms that capture persona progression narratives.

The forms in this module share validation behaviour for description fields used by the
Will → Meaning → Knowledge → Wisdom hierarchy. They provide a consistent UX (textarea
widgets with guidance text) and guarantee minimum content length before persisting
user submissions.
"""

from django import forms

from .models import Knowledge, Meaning, Will, Wisdom


class BaseDescriptionForm(forms.ModelForm):
    """Base form with shared validation for progression descriptions."""

    def clean_description(self):
        """Enforce non-empty, minimally descriptive content."""

        description = self.cleaned_data.get("description")
        if not description:
            raise forms.ValidationError("Description cannot be empty.")
        if len(description.strip()) < 10:
            raise forms.ValidationError("Description must be at least 10 characters long.")
        return description.strip()


class WillForm(BaseDescriptionForm):
    """Collect narrative context when users define an overarching will."""

    class Meta:
        model = Will
        fields = ["description"]
        widgets = {
            "description": forms.Textarea(
                attrs={"class": "form-control", "rows": 4, "placeholder": "Describe your will..."}
            ),
        }


class MeaningForm(BaseDescriptionForm):
    """Capture specific interpretations that ladder up to a will."""

    class Meta:
        model = Meaning
        fields = ["description"]
        widgets = {
            "description": forms.Textarea(
                attrs={"class": "form-control", "rows": 4, "placeholder": "Describe the meaning..."}
            ),
        }


class KnowledgeForm(BaseDescriptionForm):
    """Record actionable knowledge associated with a meaning."""

    class Meta:
        model = Knowledge
        fields = ["description"]
        widgets = {
            "description": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 4,
                    "placeholder": "Describe the knowledge...",
                }
            ),
        }


class WisdomForm(BaseDescriptionForm):
    """Document practical wisdom extracted from knowledge entries."""

    class Meta:
        model = Wisdom
        fields = ["description"]
        widgets = {
            "description": forms.Textarea(
                attrs={"class": "form-control", "rows": 4, "placeholder": "Describe the wisdom..."}
            ),
        }
