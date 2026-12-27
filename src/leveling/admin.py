from django.contrib import admin

from .models import Attribute, AttributeLevel, Skill, SkillLevel


@admin.register(Attribute)
class AttributeAdmin(admin.ModelAdmin):
    list_display = ("name", "description")
    search_fields = ("name", "description")
    list_filter = ("name",)
    actions = ["merge_attributes"]

    def merge_attributes(self, request, queryset):
        # Logic for merging selected attributes
        # TODO(P2, 4d): Implement merge logic: combine Attribute instances, update related
        # Skills/Levels, and handle conflicts. (Tracked in TASKLIST.md:
        # TK-20250310-016.)
        pass

    merge_attributes.short_description = "Merge selected attributes"


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = ("name", "attribute", "description_preview")
    search_fields = ("name", "description")
    list_filter = ("attribute",)
    actions = ["delete_selected_skills"]

    def description_preview(self, obj):
        return obj.description[:50] + ("..." if len(obj.description) > 50 else "")

    description_preview.short_description = "Description Preview"


@admin.register(SkillLevel)
class SkillLevelAdmin(admin.ModelAdmin):
    list_display = ("persona", "skill", "level", "experience_points")
    search_fields = ("persona__name", "skill__name")
    list_filter = ("level",)


@admin.register(AttributeLevel)
class AttributeLevelAdmin(admin.ModelAdmin):
    list_display = ("persona", "attribute", "total_points")
    search_fields = ("persona__name", "attribute__name")
