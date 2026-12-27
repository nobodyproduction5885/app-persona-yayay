from django.urls import path

from .views import (
    AttributeCreateView,
    AttributeDetailView,
    AttributeListView,
    SkillCreateView,
    SkillDetailView,
    SkillListView,
)

app_name = "leveling"

urlpatterns = [
    path("attributes/", AttributeListView.as_view(), name="attributes_list"),
    path("attributes/<int:pk>/", AttributeDetailView.as_view(), name="attribute_detail"),
    path("attributes/create/", AttributeCreateView.as_view(), name="create_attribute"),
    path("skills/", SkillListView.as_view(), name="skills_list"),
    path("skills/<int:pk>/", SkillDetailView.as_view(), name="skill_detail"),
    path("skills/create/", SkillCreateView.as_view(), name="create_skill"),
]
