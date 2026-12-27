from django.contrib import admin

from .models import BadgeTransaction, TokenTransaction


@admin.register(TokenTransaction)
class TokenTransactionAdmin(admin.ModelAdmin):
    list_display = ("user", "amount", "transaction_type", "created_at")
    search_fields = ("user__username",)
    list_filter = ("transaction_type",)


@admin.register(BadgeTransaction)
class BadgeTransactionAdmin(admin.ModelAdmin):
    list_display = ("user", "badge", "created_at")
    search_fields = ("user__username", "badge__name")
