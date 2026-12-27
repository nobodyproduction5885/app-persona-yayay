from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect, render

from .forms import ProfileCompletionForm, UserRegistrationForm


@login_required
def profile(request, user_id):
    """Render only the authenticated user's own profile."""

    if request.user.pk != user_id:
        # Do not reveal whether another account identifier exists.
        raise Http404("Profile not found")
    context = {
        "user": request.user,
        "mode": "profile",
    }
    return render(request, "app/users.html", context)


def register(request):
    if request.method == "POST":
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect("users:complete_profile")
    else:
        form = UserRegistrationForm()
    context = {
        "form": form,
        "mode": "register",
    }
    return render(request, "app/users.html", context)


@login_required
def complete_profile(request):
    if request.method == "POST":
        form = ProfileCompletionForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            return redirect("home:home")
    else:
        form = ProfileCompletionForm(instance=request.user)
    context = {
        "form": form,
        "mode": "complete_profile",
    }
    return render(request, "app/users.html", context)


def verify_email(request, uid):
    """Reject the legacy numeric-ID verification route.

    Signed, expiring verification links must be handled by django-allauth. Returning
    the same 404 for every identifier prevents account enumeration while the legacy
    route remains present for compatibility.
    """

    raise Http404("Verification link not found")
