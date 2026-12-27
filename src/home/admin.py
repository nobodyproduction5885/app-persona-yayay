from django.contrib import admin

from .models import ChatFeed, HomePageContent, ImageFeed, LandingPage, PersonaFeed, PromptsFeed


@admin.register(HomePageContent)
class HomePageContentAdmin(admin.ModelAdmin):
    list_display = ("title", "status", "created_at", "updated_at", "is_active")
    search_fields = ("title", "content")
    list_filter = ("status", "is_active")
    ordering = ("-created_at",)


class FeedAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "created_at", "updated_at")
    search_fields = ("title", "user__username")
    list_filter = ("user",)
    ordering = ("-created_at",)


@admin.register(PersonaFeed)
class PersonaFeedAdmin(FeedAdmin):
    # TODO(P3, 1d): Add PersonaFeedAdmin customizations (e.g., readonly_fields, inlines) if needed. (Tracked in TASKLIST.md: TK-20250310-020.)
    pass


@admin.register(ChatFeed)
class ChatFeedAdmin(FeedAdmin):
    # TODO(P3, 1d): Add ChatFeedAdmin customizations (e.g., moderation actions) if needed. (Tracked in TASKLIST.md: TK-20250310-020.)
    pass


@admin.register(ImageFeed)
class ImageFeedAdmin(FeedAdmin):
    # TODO(P3, 1d): Add ImageFeedAdmin customizations (e.g., image preview) to improve admin UX. (Tracked in TASKLIST.md: TK-20250310-020.)
    pass


@admin.register(PromptsFeed)
class PromptsFeedAdmin(FeedAdmin):
    # TODO(P3, 1d): Add PromptsFeedAdmin customizations (e.g., filtering by persona or prompt type). (Tracked in TASKLIST.md: TK-20250310-020.)
    pass


@admin.register(LandingPage)
class LandingPageAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "created_at")
    search_fields = ("title", "content", "slug")
    ordering = ("-created_at",)
