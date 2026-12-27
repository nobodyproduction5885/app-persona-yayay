from django import forms

from .models import Prompt


class PromptForm(forms.ModelForm):
    """Edit prompt fields without exposing unrelated persona records."""

    is_public = forms.BooleanField(
        required=False,
        initial=False,
        help_text="Leave unchecked to keep this prompt private to your account.",
    )

    class Meta:
        model = Prompt
        fields = ["text", "category", "rating", "engagement_type", "is_public"]

    def clean_text(self):
        text = self.cleaned_data.get("text", "")
        if len(text) < 10:
            raise forms.ValidationError("The prompt text must be at least 10 characters long.")
        return text
