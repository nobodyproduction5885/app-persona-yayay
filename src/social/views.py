from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    RedirectView,
    UpdateView,
)

from .forms import CategoryForm, PostForm, TagForm
from .models import Category, Comment, Follow, Like, Notification, Post, Share, Tag
from .tasks import cache_post, notify_users

User = get_user_model()


class AdminRequiredMixin(UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_staff or self.request.user.is_superuser


class TagCreateView(AdminRequiredMixin, CreateView):
    model = Tag
    form_class = TagForm
    template_name = "social/tag_form.html"
    success_url = reverse_lazy("social:tag_list")


class TagUpdateView(AdminRequiredMixin, UpdateView):
    model = Tag
    form_class = TagForm
    template_name = "social/tag_form.html"
    success_url = reverse_lazy("social:tag_list")


class TagDeleteView(AdminRequiredMixin, DeleteView):
    model = Tag
    template_name = "social/tag_confirm_delete.html"
    success_url = reverse_lazy("social:tag_list")


class CategoryCreateView(AdminRequiredMixin, CreateView):
    model = Category
    form_class = CategoryForm
    template_name = "social/category_form.html"
    success_url = reverse_lazy("social:category_list")


class CategoryUpdateView(AdminRequiredMixin, UpdateView):
    model = Category
    form_class = CategoryForm
    template_name = "social/category_form.html"
    success_url = reverse_lazy("social:category_list")


class CategoryDeleteView(AdminRequiredMixin, DeleteView):
    model = Category
    template_name = "social/category_confirm_delete.html"
    success_url = reverse_lazy("social:category_list")


class TagDetailView(DetailView):
    model = Tag
    template_name = "social/tag_detail.html"


class TagListView(ListView):
    model = Tag
    template_name = "social/tag_list.html"
    paginate_by = 10


class CategoryDetailView(DetailView):
    model = Category
    template_name = "social/category_detail.html"


class CategoryListView(ListView):
    model = Category
    template_name = "social/category_list.html"
    paginate_by = 10


class NotificationListView(LoginRequiredMixin, ListView):
    model = Notification
    template_name = "social/notification_list.html"
    context_object_name = "notifications"

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user).order_by("-created_at")


class NotificationReadView(LoginRequiredMixin, RedirectView):
    pattern_name = "social:list_notifications"

    def get(self, request, *args, **kwargs):
        notification = get_object_or_404(Notification, pk=kwargs["pk"], user=self.request.user)
        notification.is_read = True
        notification.save()
        return super().get(request, *args, **kwargs)


class NotificationDeleteView(LoginRequiredMixin, DeleteView):
    model = Notification
    template_name = "social/notification_confirm_delete.html"
    success_url = reverse_lazy("social:list_notifications")

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user)


class FollowView(LoginRequiredMixin, View):
    def post(self, request, followed_user_id):
        followed_user = get_object_or_404(User, pk=followed_user_id)
        if request.user == followed_user:
            return redirect("social:profile", pk=followed_user_id)

        follow, created = Follow.objects.get_or_create(
            follower=request.user, followed=followed_user
        )
        if not created:
            follow.delete()
        return redirect("social:profile", pk=followed_user_id)


class PostListView(ListView):
    model = Post
    template_name = "social/post_list.html"
    context_object_name = "posts"
    paginate_by = 10

    def get_queryset(self):
        return Post.objects.filter(is_active=True).order_by("-created_at")


class CreatePostAjaxView(LoginRequiredMixin, View):
    @method_decorator(csrf_exempt)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

    def post(self, request, *args, **kwargs):
        form = PostForm(request.POST, user=request.user)
        if form.is_valid():
            post = form.save()
            return JsonResponse({"success": True, "content": post.content, "title": post.title})
        return JsonResponse({"success": False, "error": form.errors})


class PostCreateView(LoginRequiredMixin, CreateView):
    model = Post
    form_class = PostForm
    template_name = "social/post_form.html"
    success_url = reverse_lazy("social:list_posts")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        response = super().form_valid(form)
        cache_post.delay(self.object.pk)
        notify_users.delay(self.object.pk)
        return response


class PostDetailView(DetailView):
    model = Post
    template_name = "social/post_detail.html"


class PostUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = Post
    form_class = PostForm
    template_name = "social/post_form.html"

    def test_func(self):
        return self.request.user == self.get_object().author

    def get_success_url(self):
        return reverse("social:post_detail", kwargs={"pk": self.object.pk})

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs


class PostDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Post
    template_name = "social/post_confirm_delete.html"
    success_url = reverse_lazy("social:list_posts")

    def test_func(self):
        return self.request.user == self.get_object().author


class LikeListView(LoginRequiredMixin, ListView):
    model = Like
    template_name = "social/like_list.html"
    context_object_name = "likes"
    paginate_by = 10

    def get_queryset(self):
        return Like.objects.filter(user=self.request.user)


class ShareListView(LoginRequiredMixin, ListView):
    model = Share
    template_name = "social/share_list.html"
    context_object_name = "shares"
    paginate_by = 10

    def get_queryset(self):
        return Share.objects.filter(user=self.request.user)


class CommentListView(LoginRequiredMixin, ListView):
    model = Comment
    template_name = "social/comment_list.html"
    context_object_name = "comments"
    paginate_by = 10

    def get_queryset(self):
        return Comment.objects.filter(user=self.request.user)


class BaseFeedView(LoginRequiredMixin, ListView):
    context_object_name = "posts"
    paginate_by = 10

    def get_queryset(self):
        return Post.objects.filter(is_active=True).order_by("-created_at")


class UserFeedView(BaseFeedView):
    template_name = "social/user_feed.html"

    def get_queryset(self):
        return super().get_queryset().filter(author=self.request.user)


class PersonaFeedView(BaseFeedView):
    template_name = "social/persona_feed.html"

    def get_queryset(self):
        persona_id = self.kwargs.get("persona_id")
        return super().get_queryset().filter(persona_id=persona_id)


class TopicFeedView(BaseFeedView):
    template_name = "social/topic_feed.html"

    def get_queryset(self):
        prompts_id = self.kwargs.get("prompts_id")
        return super().get_queryset().filter(prompts_id=prompts_id)
