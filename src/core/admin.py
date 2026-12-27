from django.contrib import admin, messages

from .models import Badge, Feedback, Knowledge, Listing, Meaning, Review, Will, Wisdom


class TruncatedDescriptionMixin:
    def description_preview(self, obj):
        if obj.description:
            return obj.description[:50] + ("..." if len(obj.description) > 50 else "")
        return ""

    description_preview.short_description = "Description Preview"


class SoftDeleteAdmin(admin.ModelAdmin):
    """Provide opt-in soft delete helpers when models expose an ``is_deleted`` flag."""

    actions = ["restore_objects", "hard_delete_objects"]
    soft_delete_field = "is_deleted"

    def get_actions(self, request):
        actions = super().get_actions(request)
        if not hasattr(self.model, self.soft_delete_field):
            actions.pop("restore_objects", None)
            actions.pop("hard_delete_objects", None)
        return actions

    def _has_soft_delete_field(self, queryset) -> bool:
        return hasattr(queryset.model, self.soft_delete_field)

    def restore_objects(self, request, queryset):
        if not self._has_soft_delete_field(queryset):
            self.message_user(
                request,
                (
                    f"{queryset.model.__name__} does not define '{self.soft_delete_field}'. "
                    "Nothing to restore."
                ),
                level=messages.WARNING,
            )
            return

        updated = queryset.update(**{self.soft_delete_field: False})
        self.message_user(request, f"{updated} objects restored successfully.")

    restore_objects.short_description = "Restore selected objects"

    def hard_delete_objects(self, request, queryset):
        if not self._has_soft_delete_field(queryset):
            self.message_user(
                request,
                (
                    f"{queryset.model.__name__} does not define '{self.soft_delete_field}'. "
                    "Deleting the queryset directly."
                ),
                level=messages.WARNING,
            )
            count = queryset.count()
            queryset.delete()
            self.message_user(request, f"{count} objects permanently deleted.")
            return

        count = queryset.count()
        queryset.delete()
        self.message_user(request, f"{count} objects permanently deleted.")

    hard_delete_objects.short_description = "Permanently delete selected objects"


@admin.register(Will)
class WillAdmin(SoftDeleteAdmin, TruncatedDescriptionMixin):
    list_display = ("user", "description_preview", "created_at")
    search_fields = ("description", "user__username")
    ordering = ("-created_at",)
    list_filter = ("created_at",)


@admin.register(Meaning)
class MeaningAdmin(SoftDeleteAdmin, TruncatedDescriptionMixin):
    list_display = ("will", "description_preview", "created_at")
    search_fields = ("description", "will__description")
    list_filter = ("will", "created_at")
    ordering = ("-created_at",)


@admin.register(Knowledge)
class KnowledgeAdmin(SoftDeleteAdmin, TruncatedDescriptionMixin):
    list_display = ("meaning", "description_preview", "created_at")
    search_fields = ("description", "meaning__description")
    list_filter = ("meaning", "created_at")
    ordering = ("-created_at",)


@admin.register(Wisdom)
class WisdomAdmin(SoftDeleteAdmin, TruncatedDescriptionMixin):
    list_display = ("knowledge", "description_preview", "created_at")
    search_fields = ("description", "knowledge__description")
    list_filter = ("knowledge", "created_at")
    ordering = ("-created_at",)


@admin.register(Badge)
class BadgeAdmin(TruncatedDescriptionMixin, admin.ModelAdmin):
    list_display = ("name", "description_preview")
    search_fields = ("name", "description")
    ordering = ("name",)


@admin.register(Feedback)
class FeedbackAdmin(SoftDeleteAdmin):
    list_display = ("user", "content_preview", "created_at")
    search_fields = ("user__username", "content")
    list_filter = ("created_at",)
    ordering = ("-created_at",)

    def content_preview(self, obj):
        return obj.content[:50] + ("..." if len(obj.content) > 50 else "")

    content_preview.short_description = "Content Preview"


@admin.register(Listing)
class ListingAdmin(SoftDeleteAdmin, TruncatedDescriptionMixin):
    list_display = ("title", "price", "description_preview", "created_at")
    search_fields = ("title", "description")
    list_filter = ("created_at", "price")
    ordering = ("-created_at",)


@admin.register(Review)
class ReviewAdmin(SoftDeleteAdmin):
    list_display = ("user", "rating", "content_preview", "created_at")
    search_fields = ("user__username", "content")
    list_filter = ("created_at", "rating")
    ordering = ("-created_at",)

    def content_preview(self, obj):
        return obj.content[:50] + ("..." if len(obj.content) > 50 else "")

    content_preview.short_description = "Content Preview"
