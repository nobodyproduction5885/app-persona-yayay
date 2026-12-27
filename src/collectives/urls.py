from django.urls import path

from .views import (
    CollectiveCreateView,
    CollectiveDeleteView,
    CollectiveDetailView,
    CollectiveJoinView,
    CollectiveLeaveView,
    CollectiveListView,
    CollectiveManageMembersView,
    CollectiveUpdateView,
)

app_name = "collectives"

urlpatterns = [
    path("", CollectiveListView.as_view(), name="collective_list"),
    path("<int:pk>/", CollectiveDetailView.as_view(), name="collective_detail"),
    path("create/", CollectiveCreateView.as_view(), name="collective_create"),
    path("<int:pk>/update/", CollectiveUpdateView.as_view(), name="collective_update"),
    path("<int:pk>/delete/", CollectiveDeleteView.as_view(), name="collective_delete"),
    path("<int:pk>/join/", CollectiveJoinView.as_view(), name="collective_join"),
    path("<int:pk>/leave/", CollectiveLeaveView.as_view(), name="collective_leave"),
    path(
        "<int:pk>/manage-members/",
        CollectiveManageMembersView.as_view(),
        name="collective_manage_members",
    ),
]
