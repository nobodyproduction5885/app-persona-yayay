from __future__ import annotations

import logging
import uuid
from pathlib import Path

import pytest
from django.conf import settings
from django.http import HttpResponse
from django.test import RequestFactory

from core.configuration import ProjectSettings
from core.middleware import RequestIdMiddleware
from core.observability.logging import (
    JsonFormatter,
    RequestIdFilter,
    TraceContextFilter,
    bind_request_id,
    build_logging_config,
    clear_request_id,
)


def test_build_logging_config_includes_handlers(tmp_path: Path) -> None:
    settings = ProjectSettings(
        log_level="warning",
        log_format="json",
        log_to_console=True,
        log_to_file=False,
        log_request_id_header="X-Trace-ID",
    )

    config = build_logging_config(settings, tmp_path / "app.log")

    assert config["filters"]["request_id"]["header"] == "X-Trace-ID"
    assert "console" in config["handlers"]
    assert "file" not in config["handlers"]
    assert config["formatters"]["json"]["()"] == "core.observability.logging.JsonFormatter"
    assert config["root"]["level"] == "WARNING"


def test_build_logging_config_fallback_handler(tmp_path: Path) -> None:
    settings = ProjectSettings(
        log_to_console=False,
        log_to_file=False,
    )

    config = build_logging_config(settings, tmp_path / "fallback.log")

    assert "console" in config["handlers"], "Console handler should be forced when all disabled"


def test_request_id_filter_uses_context() -> None:
    filter_ = RequestIdFilter("X-Request-ID")
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="hello",
        args=(),
        exc_info=None,
    )

    bind_request_id("ctx-123")
    try:
        assert filter_.filter(record) is True
    finally:
        clear_request_id()

    assert record.request_id == "ctx-123"


def test_json_formatter_serialises_request_id() -> None:
    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=42,
        msg="structured",
        args=(),
        exc_info=None,
    )
    record.request_id = "abc-123"
    payload = formatter.format(record)

    assert '"request_id": "abc-123"' in payload
    assert '"message": "structured"' in payload


def test_trace_context_filter_populates_ids(monkeypatch) -> None:
    filter_ = TraceContextFilter()

    class DummyContext:
        trace_id = 0xABC
        span_id = 0x123

    class DummySpan:
        def get_span_context(self):
            return DummyContext()

    monkeypatch.setattr(
        "core.observability.logging.get_current_span",
        lambda: DummySpan(),
        raising=False,
    )

    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=55,
        msg="trace-aware",
        args=(),
        exc_info=None,
    )

    assert filter_.filter(record) is True
    assert record.trace_id == "00000000000000000000000000000abc"
    assert record.span_id == "0000000000000123"


@pytest.fixture
def request_factory() -> RequestFactory:
    return RequestFactory()


def test_request_id_middleware_preserves_header(request_factory: RequestFactory) -> None:
    header = settings.REQUEST_ID_HEADER
    meta_name = f"HTTP_{header.upper().replace('-', '_')}"
    request = request_factory.generic("GET", "/", **{meta_name: "incoming"})

    def get_response(req):
        assert req.request_id == "incoming"
        return HttpResponse("ok")

    middleware = RequestIdMiddleware(get_response)
    response = middleware(request)

    assert response.headers[header] == "incoming"


def test_request_id_middleware_generates_when_missing(
    request_factory: RequestFactory, monkeypatch
) -> None:
    header = settings.REQUEST_ID_HEADER
    fake_uuid = uuid.UUID("12345678-1234-5678-1234-567812345678")
    monkeypatch.setattr(uuid, "uuid4", lambda: fake_uuid)

    request = request_factory.generic("GET", "/")

    def get_response(req):
        assert req.request_id == str(fake_uuid)
        return HttpResponse("ok")

    middleware = RequestIdMiddleware(get_response)
    response = middleware(request)

    assert response.headers[header] == str(fake_uuid)
