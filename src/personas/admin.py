from django.contrib import admin

from .models import Persona


@admin.register(Persona)
class PersonaAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "public", "created_at", "description_preview")
    search_fields = ("name", "description")
    list_filter = ("public", "created_at", "user")

    def description_preview(self, obj):
        return obj.description[:50] + ("..." if len(obj.description) > 50 else "")

    description_preview.short_description = "Description Preview"


"""
@admin.register(Possession)
class PossessionAdmin(admin.ModelAdmin):
    list_display = ('name', 'user', 'collective', 'created_at', 'description_preview')
    search_fields = ('name', 'description')
    list_filter = ('created_at', 'collective', 'user')
    ordering = ('-created_at',)
    actions = ['delete_selected_possessions']

    def description_preview(self, obj):
        return obj.description[:50] + ('...' if len(obj.description) > 50 else '')

    description_preview.short_description = 'Description Preview'

    def delete_selected_possessions(self, request, queryset):
        queryset.delete()
        self.message_user(request, "Selected possessions have been deleted.")
    
    delete_selected_possessions.short_description = "Delete selected possessions"

class TruncatedDescriptionMixin:
    def description_preview(self, obj):
        return obj.description[:50] + ('...' if len(obj.description) > 50 else '')

    description_preview.short_description = 'Description Preview'

@admin.register(Solution)
class SolutionAdmin(admin.ModelAdmin, TruncatedDescriptionMixin):
    list_display = ('title', 'problem', 'cost', 'description_preview', 'created_at')
    search_fields = ('title', 'description')
    list_filter = ('problem', 'cost', 'created_at')

@admin.register(Problem)
class ProblemAdmin(admin.ModelAdmin):
    list_display = ('title', 'goal', 'description_preview', 'created_at')
    search_fields = ('title', 'description')
    list_filter = ('goal', 'created_at')

    def description_preview(self, obj):
        return obj.description[:50] + ('...' if len(obj.description) > 50 else '')

    description_preview.short_description = 'Description Preview'


from django.contrib import admin
from .models import Goal

@admin.register(Goal)
class GoalAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'target_date', 'progress_percentage', 'description_preview')
    search_fields = ('title', 'description')
    list_filter = ('user', 'target_date', 'collective', 'created_at')

    def description_preview(self, obj):
        return obj.description[:50] + ('...' if len(obj.description) > 50 else '')

    description_preview.short_description = 'Description Preview'

    def progress_percentage(self, obj):
        return f"{obj.progress()}%"

    progress_percentage.short_description = 'Progress'

"""
