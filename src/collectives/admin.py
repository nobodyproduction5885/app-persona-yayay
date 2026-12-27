from django.contrib import admin

from .models import Collective, CollectiveMembership, CollectiveMembershipAudit


class CollectiveMembershipInline(admin.TabularInline):
    model = CollectiveMembership
    extra = 1
    autocomplete_fields = ["user"]
    readonly_fields = ["date_joined"]


@admin.register(Collective)
class CollectiveAdmin(admin.ModelAdmin):
    list_display = ("name", "description")
    search_fields = ("name", "description")
    inlines = [CollectiveMembershipInline]


@admin.register(CollectiveMembership)
class CollectiveMembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "collective", "role", "date_joined")
    search_fields = ("user__username", "collective__name")
    list_filter = ("role",)
    autocomplete_fields = ["user", "collective"]
    readonly_fields = ["date_joined"]


@admin.register(CollectiveMembershipAudit)
class CollectiveMembershipAuditAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "collective",
        "member",
        "actor",
        "action",
        "old_role",
        "new_role",
        "request_id",
    )
    search_fields = (
        "collective__name",
        "member__username",
        "actor__username",
        "action",
        "request_id",
    )
    list_filter = ("action", "old_role", "new_role")
    autocomplete_fields = ["collective", "member", "actor"]
    readonly_fields = ("created_at", "metadata", "request_id")
