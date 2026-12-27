"""Class-based views supporting collective discovery and moderation."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    TemplateView,
    UpdateView,
)

from .forms import CollectiveForm
from .models import Collective, CollectiveMembership
from .services import add_member, change_member_role, remove_member


class CollectiveListView(LoginRequiredMixin, ListView):
    """List the collectives the user can access, decorating each with role state."""

    model = Collective
    template_name = "collectives/collectives_list.html"
    context_object_name = "collectives"
    paginate_by = 10  # Show 10 collectives per page

    def get_context_data(self, **kwargs):
        """Annotate collectives with per-user admin flags for UI toggles."""

        context = super().get_context_data(**kwargs)
        user = self.request.user
        # Add admin status for each collective
        collectives_with_admin_status = []
        for collective in context["collectives"]:
            collective.is_user_admin = collective.is_admin(user)
            collectives_with_admin_status.append(collective)
        context["collectives"] = collectives_with_admin_status
        return context


class CollectiveDetailView(LoginRequiredMixin, DetailView):
    """Render a single collective along with membership roster details."""

    model = Collective
    template_name = "collectives/collective_detail.html"
    context_object_name = "collective"

    def get_context_data(self, **kwargs):
        """Expose membership status so templates can branch on permissions."""

        context = super().get_context_data(**kwargs)
        collective = self.get_object()
        user = self.request.user
        context["is_member"] = collective.is_member(user)
        context["is_admin"] = collective.is_admin(user)
        context["memberships"] = collective.collective_memberships.select_related("user")
        return context


class CollectiveCreateView(LoginRequiredMixin, SuccessMessageMixin, CreateView):
    """Allow authenticated users to create a new collective."""

    model = Collective
    form_class = CollectiveForm
    template_name = "collectives/collective_form.html"
    success_url = reverse_lazy("collectives:collective_list")
    success_message = "Collective created successfully!"

    def form_valid(self, form):
        """Assign the creator as an administrator once the object is saved."""

        response = super().form_valid(form)
        add_member(
            collective=self.object,
            member=self.request.user,
            actor=self.request.user,
            role="admin",
            metadata={
                "source": "CollectiveCreateView",
                "request_id": getattr(self.request, "request_id", None),
            },
        )
        return response


class CollectiveUpdateView(
    LoginRequiredMixin, UserPassesTestMixin, SuccessMessageMixin, UpdateView
):
    """Allow collective administrators to update core metadata."""

    model = Collective
    form_class = CollectiveForm
    template_name = "collectives/collective_form.html"
    success_url = reverse_lazy("collectives:collective_list")
    success_message = "Collective updated successfully!"

    def test_func(self):
        """Restrict editing to users who hold an admin membership."""

        collective = self.get_object()
        return collective.is_admin(self.request.user)


class CollectiveDeleteView(
    LoginRequiredMixin, UserPassesTestMixin, SuccessMessageMixin, DeleteView
):
    """Allow administrators to delete their collective."""

    model = Collective
    template_name = "collectives/collective_confirm_delete.html"
    success_url = reverse_lazy("collectives:collective_list")
    success_message = "Collective deleted successfully!"

    def test_func(self):
        """Ensure only collective administrators can perform deletions."""

        collective = self.get_object()
        return collective.is_admin(self.request.user)


class CollectiveJoinView(LoginRequiredMixin, View):
    """Handle join requests, creating a membership if one does not already exist."""

    def post(self, request, pk):
        collective = get_object_or_404(Collective, pk=pk)
        result = add_member(
            collective=collective,
            member=request.user,
            actor=request.user,
            metadata={
                "source": "CollectiveJoinView",
                "request_id": getattr(request, "request_id", None),
            },
        )
        if result.audit is not None:
            messages.success(request, f"You have joined {collective.name}.")
        else:
            messages.warning(request, f"You are already a member of {collective.name}.")
        return redirect("collectives:collective_detail", pk=pk)


class CollectiveLeaveView(LoginRequiredMixin, View):
    """Allow a member to leave a collective and remove their membership link."""

    def post(self, request, pk):
        collective = get_object_or_404(Collective, pk=pk)
        membership = collective.collective_memberships.filter(user=request.user).first()
        if membership:
            remove_member(
                membership=membership,
                actor=request.user,
                metadata={
                    "source": "CollectiveLeaveView",
                    "request_id": getattr(request, "request_id", None),
                },
            )
            messages.success(request, f"You have left {collective.name}.")
        else:
            messages.warning(request, f"You are not a member of {collective.name}.")
        return redirect("collectives:collective_list")


class CollectiveManageMembersView(LoginRequiredMixin, UserPassesTestMixin, TemplateView):
    """Administrative screen for adjusting collective membership roles."""

    template_name = "collectives/collective_manage_members.html"

    def test_func(self):
        """Check that the requesting user is an administrator for the collective."""

        collective = get_object_or_404(Collective, pk=self.kwargs["pk"])
        return collective.is_admin(self.request.user)

    def get_context_data(self, **kwargs):
        """Attach membership roster data required for the management view."""

        context = super().get_context_data(**kwargs)
        collective = get_object_or_404(Collective, pk=self.kwargs["pk"])
        context["collective"] = collective
        context["memberships"] = collective.collective_memberships.select_related("user")
        return context

    def post(self, request, *args, **kwargs):
        """Remove or promote members based on the incoming form action."""

        collective = get_object_or_404(Collective, pk=self.kwargs["pk"])
        action = request.POST.get("action")
        membership_id = request.POST.get("membership_id")
        membership = get_object_or_404(CollectiveMembership, pk=membership_id)

        metadata = {
            "source": "CollectiveManageMembersView",
            "request_id": getattr(request, "request_id", None),
        }

        if action == "remove":
            remove_member(membership=membership, actor=request.user, metadata=metadata)
            messages.success(
                request, f"{membership.user.username} has been removed from the collective."
            )
        elif action == "change_role":
            new_role = request.POST.get("role")
            if new_role not in dict(CollectiveMembership.ROLE_CHOICES):
                messages.error(request, "Invalid role selection provided.")
                return redirect("collectives:collective_manage_members", pk=collective.pk)
            change_member_role(
                membership=membership,
                actor=request.user,
                new_role=new_role,
                metadata=metadata,
            )
            messages.success(request, f"{membership.user.username}'s role has been updated.")
        return redirect("collectives:collective_manage_members", pk=collective.pk)


# TODO(P2, 4d): Introduce bulk role updates via async tasks so large
# collectives do not need to execute dozens of synchronous requests when
# onboarding a cohort. (Tracked in TASKLIST.md: TK-20250310-012.)
