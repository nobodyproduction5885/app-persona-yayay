from django.urls import path

from .views import (
    ContentHomeView,
    PersonaChatCreateView,
    PersonaChatDetailView,
    PersonaChatListView,
    PersonaImageCreateView,
    PersonaImageDetailView,
    PersonaImageListView,
    SelectPersonaView,
)

app_name = "content"

urlpatterns = [
    path("home/", ContentHomeView.as_view(), name="content_home"),
    path("select-persona/", SelectPersonaView.as_view(), name="select_persona"),
    path("create-chat/", PersonaChatCreateView.as_view(), name="create_chat"),
    path("chats/", PersonaChatListView.as_view(), name="chat_list"),
    path("chats/<int:pk>/", PersonaChatDetailView.as_view(), name="chat_detail"),
    path("create-image/", PersonaImageCreateView.as_view(), name="create_image"),
    path("images/", PersonaImageListView.as_view(), name="image_list"),
    path("images/<int:pk>/", PersonaImageDetailView.as_view(), name="image_detail"),
]
