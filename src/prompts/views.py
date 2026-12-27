from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q, QuerySet
from django.http import HttpRequest
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from .forms import PromptForm
from .models import Prompt


class PromptVisibilityMixin:
    """Limit prompt reads to public records or records owned by the requester."""

    request: HttpRequest

    def get_queryset(self) -> QuerySet[Prompt]:
        queryset = Prompt.objects.select_related("author", "category")
        user = self.request.user
        if user.is_authenticated:
            return queryset.filter(Q(is_public=True) | Q(author=user)).distinct()
        return queryset.filter(is_public=True)


class PromptListView(PromptVisibilityMixin, ListView):
    model = Prompt
    template_name = "prompts/prompt_list.html"
    context_object_name = "prompts"
    paginate_by = 10


class PromptDetailView(PromptVisibilityMixin, DetailView):
    model = Prompt
    template_name = "prompts/prompt_detail.html"
    context_object_name = "prompt"


class PromptCreateView(LoginRequiredMixin, CreateView):
    model = Prompt
    form_class = PromptForm
    template_name = "prompts/prompt_form.html"
    success_url = reverse_lazy("prompts:prompt_list")

    def form_valid(self, form):
        form.instance.author = self.request.user
        return super().form_valid(form)


class OwnedPromptQuerysetMixin:
    """Return only prompts owned by the authenticated requester."""

    request: HttpRequest

    def get_queryset(self) -> QuerySet[Prompt]:
        return Prompt.objects.filter(author=self.request.user).select_related("author", "category")


class PromptUpdateView(LoginRequiredMixin, OwnedPromptQuerysetMixin, UpdateView):
    model = Prompt
    form_class = PromptForm
    template_name = "prompts/prompt_form.html"
    success_url = reverse_lazy("prompts:prompt_list")


class PromptDeleteView(LoginRequiredMixin, OwnedPromptQuerysetMixin, DeleteView):
    model = Prompt
    template_name = "prompts/prompt_confirm_delete.html"
    success_url = reverse_lazy("prompts:prompt_list")
