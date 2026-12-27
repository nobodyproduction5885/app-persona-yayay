from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse_lazy
from django.views.generic import CreateView, DetailView, ListView

from .forms import AttributeForm, SkillForm
from .models import Attribute, Skill


class AttributeListView(LoginRequiredMixin, ListView):
    model = Attribute
    template_name = "leveling/leveling.html"
    context_object_name = "attributes"
    paginate_by = 10
    ordering = ("pk",)  # Stable page boundaries; no model default ordering.

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["mode"] = "list_attributes"
        return context


class AttributeDetailView(LoginRequiredMixin, DetailView):
    model = Attribute
    template_name = "leveling/leveling.html"
    context_object_name = "attribute"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "skills": Skill.objects.filter(attribute=self.object),
            }
        )
        context["mode"] = "detail_attribute"
        return context


class SkillListView(LoginRequiredMixin, ListView):
    model = Skill
    template_name = "leveling/leveling.html"
    context_object_name = "skills"
    paginate_by = 10
    ordering = ("pk",)  # Stable page boundaries; no model default ordering.

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["mode"] = "list_skills"
        return context


class SkillDetailView(LoginRequiredMixin, DetailView):
    model = Skill
    template_name = "leveling/leveling.html"
    context_object_name = "skill"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["mode"] = "detail_skill"
        return context


class AttributeCreateView(LoginRequiredMixin, CreateView):
    model = Attribute
    form_class = AttributeForm
    template_name = "leveling/form.html"
    success_url = reverse_lazy("leveling:attributes_list")

    def form_valid(self, form):
        messages.success(self.request, "Attribute created successfully!")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["mode"] = "create_attribute"
        return context


class SkillCreateView(LoginRequiredMixin, CreateView):
    model = Skill
    form_class = SkillForm
    template_name = "leveling/form.html"
    success_url = reverse_lazy("leveling:skills_list")

    def form_valid(self, form):
        messages.success(self.request, "Skill created successfully!")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["mode"] = "create_skill"
        return context
