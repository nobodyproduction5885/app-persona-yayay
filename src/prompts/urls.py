# File: prompts/urls.py
from django.urls import path

from .views import (
    PromptCreateView,
    PromptDeleteView,
    PromptDetailView,
    PromptListView,
    PromptUpdateView,
)

app_name = "prompts"

urlpatterns = [
    path("", PromptListView.as_view(), name="prompt_list"),
    path("<int:pk>/", PromptDetailView.as_view(), name="prompt_detail"),
    path("create/", PromptCreateView.as_view(), name="prompt_create"),
    path("<int:pk>/update/", PromptUpdateView.as_view(), name="prompt_update"),
    path("<int:pk>/delete/", PromptDeleteView.as_view(), name="prompt_delete"),
]
