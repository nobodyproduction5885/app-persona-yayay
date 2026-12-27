"""Persona interface layer backed by clean architecture use cases."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render

from personas.application.services import PersonaService
from personas.domain.exceptions import (
    PersonaNameConflictError,
    PersonaNotFoundError,
    PersonaOwnershipError,
)
from personas.forms import PersonaForm
from personas.infrastructure.repositories import DjangoPersonaRepository


def _service() -> PersonaService:
    return PersonaService(DjangoPersonaRepository())


@login_required
def personas_list(request: HttpRequest) -> HttpResponse:
    service = _service()
    try:
        page_number = int(request.GET.get("page", "1"))
    except (TypeError, ValueError):
        page_number = 1
    page_obj = service.paginate_for_user(user_id=request.user.id, page=page_number)
    context = {
        "page_obj": page_obj,
        "form": PersonaForm(user_id=request.user.id),
        "mode": "list",
    }
    return render(request, "personas/personas.html", context)


def persona_detail(request: HttpRequest, persona_id: int) -> HttpResponse:
    service = _service()
    try:
        persona = service.get_persona(persona_id=persona_id)
    except PersonaNotFoundError as exc:  # pragma: no cover - delegated to Django 404
        raise Http404("Persona not found") from exc

    is_owner = request.user.is_authenticated and persona.user_id == request.user.id
    if not persona.public and not is_owner:
        # Do not reveal whether a private persona exists.
        raise Http404("Persona not found")

    context = {
        "persona": persona,
        "is_owner": is_owner,
        "mode": "detail",
    }
    return render(request, "personas/personas.html", context)


@login_required
def create_persona(request: HttpRequest) -> HttpResponse:
    service = _service()
    if request.method == "POST":
        form = PersonaForm(
            request.POST,
            request.FILES,
            user_id=request.user.id,
        )
        if form.is_valid():
            try:
                service.create_persona(data=form.to_create_command())
            except PersonaNameConflictError:
                form.add_error("name", "You already have a persona with this name.")
            else:
                messages.success(request, "Persona created successfully!")
                return redirect("personas:personas_list")
    else:
        form = PersonaForm(user_id=request.user.id)
    context = {
        "form": form,
        "mode": "create",
    }
    return render(request, "personas/personas.html", context)


@login_required
def update_persona(request: HttpRequest, persona_id: int) -> HttpResponse:
    service = _service()
    try:
        persona = service.get_persona(persona_id=persona_id, user_id=request.user.id)
    except PersonaNotFoundError as exc:
        raise Http404("Persona not found") from exc
    except PersonaOwnershipError:
        messages.error(request, "You are not authorized to edit this persona.")
        return redirect("personas:personas_list")

    if request.method == "POST":
        form = PersonaForm(
            request.POST,
            request.FILES,
            user_id=request.user.id,
            allow_image_removal=True,
        )
        if form.is_valid():
            try:
                service.update_persona(
                    persona_id=persona_id,
                    user_id=request.user.id,
                    data=form.to_update_command(),
                )
            except PersonaNameConflictError:
                form.add_error("name", "You already have a persona with this name.")
            except PersonaOwnershipError:
                messages.error(request, "You are not authorized to edit this persona.")
                return redirect("personas:personas_list")
            else:
                messages.success(request, "Persona updated successfully!")
                return redirect("personas:personas_list")
    else:
        form = PersonaForm(
            user_id=request.user.id,
            allow_image_removal=True,
            initial={
                "name": persona.name,
                "description": persona.description,
                "public": persona.public,
                "pronouns": persona.pronouns or "",
                "timezone": persona.timezone,
            },
        )
    context = {
        "form": form,
        "persona": persona,
        "mode": "update",
    }
    return render(request, "personas/personas.html", context)


@login_required
def delete_persona(request: HttpRequest, persona_id: int) -> HttpResponse:
    service = _service()
    try:
        persona = service.get_persona(persona_id=persona_id, user_id=request.user.id)
    except PersonaNotFoundError as exc:
        raise Http404("Persona not found") from exc
    except PersonaOwnershipError:
        messages.error(request, "You are not authorized to delete this persona.")
        return redirect("personas:personas_list")

    if request.method == "POST":
        try:
            service.delete_persona(persona_id=persona_id, user_id=request.user.id)
        except PersonaOwnershipError:
            messages.error(request, "You are not authorized to delete this persona.")
        else:
            messages.success(request, "Persona deleted successfully!")
        return redirect("personas:personas_list")

    context = {
        "persona": persona,
        "mode": "delete",
    }
    return render(request, "personas/personas.html", context)
