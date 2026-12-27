from django import forms

from .models import Attribute, Skill, SkillLevel


class AttributeForm(forms.ModelForm):
    class Meta:
        model = Attribute
        fields = ["name", "description"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4, "cols": 40}),
        }


class SkillForm(forms.ModelForm):
    class Meta:
        model = Skill
        fields = ["attribute", "name", "description"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4, "cols": 40}),
        }

    def clean_name(self):
        name = self.cleaned_data.get("name")
        attribute = self.cleaned_data.get("attribute")
        if Skill.objects.filter(name=name, attribute=attribute).exists():
            raise forms.ValidationError(
                "Skill with this name already exists for the selected attribute."
            )
        return name


class SkillLevelForm(forms.ModelForm):
    class Meta:
        model = SkillLevel
        fields = ["persona", "skill", "experience_points", "level"]
        widgets = {
            "experience_points": forms.NumberInput(attrs={"min": 0}),
        }
