"""Custom middleware components for cross-cutting concerns."""

from __future__ import annotations

import uuid
from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse

from core.observability import bind_request_id, clear_request_id


class RequestIdMiddleware:
    """Attach a correlation identifier to each request and response."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response
        self.header_name = getattr(settings, "REQUEST_ID_HEADER", "X-Request-ID")

    def __call__(self, request: HttpRequest) -> HttpResponse:
        incoming_request_id = request.headers.get(self.header_name)
        request_id = incoming_request_id or str(uuid.uuid4())
        bind_request_id(request_id)
        request.request_id = request_id  # type: ignore[attr-defined]

        try:
            response = self.get_response(request)
        finally:
            clear_request_id()

        response.headers[self.header_name] = request_id
        return response
