from django.contrib import admin

from .models import Category, Comment, Follow, Like, Notification, Post, PostImage, Share, Tag


class BaseAdmin(admin.ModelAdmin):
    list_filter = ["created_at"]
    ordering = ["-created_at"]
    search_fields = []

    def get_search_fields(self, request):
        return self.search_fields


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ["name", "slug"]
    search_fields = ["name", "slug"]


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "slug"]
    search_fields = ["name", "slug"]
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ["user", "message_preview", "is_read", "created_at"]
    list_filter = ["is_read", "created_at"]
    search_fields = ["user__username", "message"]

    def message_preview(self, obj):
        return obj.message[:50] + ("..." if len(obj.message) > 50 else "")

    message_preview.short_description = "Message Preview"


@admin.register(Share)
class ShareAdmin(BaseAdmin):
    list_display = ["user", "content_object", "created_at"]
    search_fields = ["user__username", "content_type__model"]


@admin.register(Follow)
class FollowAdmin(BaseAdmin):
    list_display = ["follower", "followed", "created_at"]
    search_fields = ["follower__username", "followed__username"]


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ["title", "author", "created_at", "updated_at", "is_active"]
    search_fields = ["title", "content", "author__username"]
    list_filter = ["author", "is_active"]


@admin.register(Like)
class LikeAdmin(BaseAdmin):
    list_display = ["user", "content_object", "created_at"]
    search_fields = ["user__username", "content_type__model"]


@admin.register(Comment)
class CommentAdmin(BaseAdmin):
    list_display = ["user", "content_object", "created_at"]
    search_fields = ["user__username", "content"]


@admin.register(PostImage)
class PostImageAdmin(admin.ModelAdmin):
    list_display = ["post", "image_preview"]
    search_fields = ["post__title"]

    def image_preview(self, obj):
        if obj.image:
            return f'<img src="{obj.image.url}" width="50">'
        return "No Image"

    image_preview.allow_tags = True
    image_preview.short_description = "Image Preview"
