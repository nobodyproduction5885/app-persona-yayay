from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    fieldsets = BaseUserAdmin.fieldsets + (
        (None, {"fields": ("bio", "profile_picture", "token_balance")}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        (None, {"fields": ("bio", "profile_picture", "token_balance")}),
    )
    list_display = ("username", "email", "is_staff", "is_active", "token_balance")
    search_fields = ("username", "email")
    list_filter = ("is_staff", "is_active")
