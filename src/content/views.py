from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, DetailView, ListView

from personas.models import Persona

from .forms import PersonaChatForm, PersonaImageForm
from .models import PersonaChat, PersonaImage


def _active_persona_for_user(request):
    """Return the session persona only when it belongs to the authenticated user."""

    persona_id = request.session.get("active_persona_id")
    if not persona_id:
        return None
    try:
        return Persona.objects.get(pk=persona_id, user=request.user)
    except Persona.DoesNotExist:
        request.session.pop("active_persona_id", None)
        return None


class ContentHomeView(LoginRequiredMixin, ListView):
    model = Persona
    template_name = "content/content_home.html"
    context_object_name = "personas"

    def get_queryset(self):
        return Persona.objects.filter(user=self.request.user).select_related("user")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["chats"] = PersonaChat.objects.filter(persona__user=self.request.user).count()
        context["images"] = PersonaImage.objects.filter(persona__user=self.request.user).count()
        return context


class SelectPersonaView(LoginRequiredMixin, ListView):
    model = Persona
    template_name = "content/select_persona.html"
    context_object_name = "personas"

    def get_queryset(self):
        return Persona.objects.filter(user=self.request.user).order_by("-created_at")

    def post(self, request, *args, **kwargs):
        persona_id = request.POST.get("persona_id")
        persona = get_object_or_404(self.get_queryset(), pk=persona_id)
        request.session["active_persona_id"] = persona.id
        messages.success(request, "Persona selected successfully.")
        return redirect("content:chat_list")


class PersonaChatListView(LoginRequiredMixin, ListView):
    model = PersonaChat
    template_name = "content/persona_chat_list.html"
    context_object_name = "chats"
    paginate_by = 10

    def get_queryset(self):
        persona = _active_persona_for_user(self.request)
        if persona is None:
            return PersonaChat.objects.none()
        return PersonaChat.objects.filter(persona=persona).select_related("persona").order_by(
            "-created_at"
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["persona"] = _active_persona_for_user(self.request)
        return context


class PersonaChatCreateView(LoginRequiredMixin, CreateView):
    model = PersonaChat
    form_class = PersonaChatForm
    template_name = "content/persona_chat_form.html"
    success_url = reverse_lazy("content:chat_list")

    def form_valid(self, form):
        persona = _active_persona_for_user(self.request)
        if persona is None:
            messages.warning(self.request, "Please select one of your personas first.")
            return redirect("content:select_persona")
        form.instance.persona = persona
        messages.success(self.request, "Chat created successfully!")
        return super().form_valid(form)


class PersonaChatDetailView(LoginRequiredMixin, DetailView):
    model = PersonaChat
    template_name = "content/persona_chat_detail.html"
    context_object_name = "chat"

    def get_queryset(self):
        persona = _active_persona_for_user(self.request)
        if persona is None:
            return PersonaChat.objects.none()
        return PersonaChat.objects.filter(persona=persona).select_related("persona")


class PersonaImageListView(LoginRequiredMixin, ListView):
    model = PersonaImage
    template_name = "content/persona_image_list.html"
    context_object_name = "images"
    paginate_by = 10

    def get_queryset(self):
        persona = _active_persona_for_user(self.request)
        if persona is None:
            return PersonaImage.objects.none()
        return PersonaImage.objects.filter(persona=persona).select_related("persona")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["persona"] = _active_persona_for_user(self.request)
        return context


class PersonaImageCreateView(LoginRequiredMixin, CreateView):
    model = PersonaImage
    form_class = PersonaImageForm
    template_name = "content/persona_image_form.html"
    success_url = reverse_lazy("content:image_list")

    def form_valid(self, form):
        persona = _active_persona_for_user(self.request)
        if persona is None:
            messages.warning(self.request, "Please select one of your personas first.")
            return redirect("content:select_persona")
        form.instance.persona = persona
        messages.success(self.request, "Image uploaded successfully!")
        return super().form_valid(form)


class PersonaImageDetailView(LoginRequiredMixin, DetailView):
    model = PersonaImage
    template_name = "content/persona_image_detail.html"
    context_object_name = "image"

    def get_queryset(self):
        persona = _active_persona_for_user(self.request)
        if persona is None:
            return PersonaImage.objects.none()
        return PersonaImage.objects.filter(persona=persona).select_related("persona")
