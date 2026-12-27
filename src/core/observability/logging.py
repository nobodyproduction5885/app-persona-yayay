"""Logging utilities and request correlation helpers."""

from __future__ import annotations

import json
import logging
from contextvars import ContextVar
from logging import LogRecord
from pathlib import Path
from collections.abc import Callable
from typing import Any

try:  # pragma: no cover - import guard depends on optional dependencies
    from opentelemetry.trace import get_current_span as _otel_get_current_span
except Exception:  # pragma: no cover - opentelemetry not installed
    get_current_span: Callable[[], Any] | None = None
else:
    get_current_span = _otel_get_current_span

from core.configuration import ProjectSettings

_LOG_RECORD_RESERVED_FIELDS = {
    "name",
    "msg",
    "args",
    "levelname",
    "levelno",
    "pathname",
    "filename",
    "module",
    "exc_info",
    "exc_text",
    "stack_info",
    "lineno",
    "funcName",
    "created",
    "msecs",
    "relativeCreated",
    "thread",
    "threadName",
    "processName",
    "process",
    "message",
}

_DEFAULT_MAX_BYTES = 5 * 1024 * 1024  # 5 MB
_DEFAULT_BACKUP_COUNT = 3

current_request_id: ContextVar[str | None] = ContextVar(
    "core_observability_request_id", default=None
)


def _handler_filters() -> list[str]:
    filters = ["request_id"]
    if get_current_span is not None:
        filters.append("trace_context")
    return filters


def _filter_config(settings: ProjectSettings) -> dict[str, Any]:
    filters: dict[str, Any] = {
        "request_id": {
            "()": "core.observability.logging.RequestIdFilter",
            "header": settings.request_id_header(),
        }
    }
    if get_current_span is not None:
        filters["trace_context"] = {
            "()": "core.observability.logging.TraceContextFilter",
        }
    return filters


def bind_request_id(request_id: str | None) -> None:
    """Bind a request identifier for log records emitted in the current context."""

    current_request_id.set(request_id)


def clear_request_id() -> None:
    """Remove any bound request identifier from the current context."""

    current_request_id.set(None)


def _meta_header_name(header: str) -> str:
    """Translate a HTTP header name to Django's META key format."""

    return "HTTP_" + header.upper().replace("-", "_")


class RequestIdFilter(logging.Filter):
    """Ensure every log record carries a ``request_id`` attribute."""

    def __init__(self, header: str) -> None:
        super().__init__()
        self.header = header
        self.meta_header = _meta_header_name(header)

    def filter(self, record: LogRecord) -> bool:
        request_id = getattr(record, "request_id", None)
        if request_id is None:
            request_id = current_request_id.get(None)
        if request_id is None:
            request = getattr(record, "request", None)
            if request is not None:
                meta = getattr(request, "META", {})
                request_id = meta.get(self.meta_header)
        record.request_id = request_id
        return True


class TraceContextFilter(logging.Filter):
    """Attach OpenTelemetry identifiers to log records when available."""

    def filter(self, record: LogRecord) -> bool:  # noqa: D401 - consistent docstring style
        if get_current_span is None:
            record.trace_id = None
            record.span_id = None
            return True
        span = get_current_span()
        if span is None:
            record.trace_id = None
            record.span_id = None
            return True
        context = span.get_span_context()
        if not context or not context.trace_id:
            record.trace_id = None
            record.span_id = None
            return True
        record.trace_id = f"{context.trace_id:032x}"
        record.span_id = f"{context.span_id:016x}"
        return True


class JsonFormatter(logging.Formatter):
    """Minimal JSON formatter that serialises log records predictably."""

    def format(self, record: LogRecord) -> str:  # noqa: D401 - inherited docs are sufficient
        message = record.getMessage()
        timestamp = self.formatTime(record, self.datefmt)
        payload: dict[str, Any] = {
            "timestamp": timestamp,
            "level": record.levelname,
            "logger": record.name,
            "message": message,
        }

        request_id = getattr(record, "request_id", None)
        if request_id is not None:
            payload["request_id"] = request_id

        trace_id = getattr(record, "trace_id", None)
        span_id = getattr(record, "span_id", None)
        if trace_id is not None:
            payload["trace_id"] = trace_id
        if span_id is not None:
            payload["span_id"] = span_id

        payload["pathname"] = record.pathname
        payload["lineno"] = record.lineno

        for key, value in record.__dict__.items():
            if key in _LOG_RECORD_RESERVED_FIELDS or key.startswith("_"):
                continue
            if key == "request_id":
                continue
            try:
                json.dumps(value)
            except TypeError:
                continue
            payload.setdefault("extra", {})[key] = value

        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        if record.stack_info:
            payload["stack"] = record.stack_info

        return json.dumps(payload, ensure_ascii=False)


def _select_formatter(settings: ProjectSettings) -> str:
    return "json" if settings.resolved_log_format() == "json" else "console"


def _build_handlers(
    settings: ProjectSettings,
    formatter_name: str,
    log_file_path: Path,
) -> tuple[dict[str, Any], list[str]]:
    outputs = settings.logging_outputs().copy()
    if not any(outputs.values()):
        outputs["console"] = True

    handlers: dict[str, Any] = {}
    handler_names: list[str] = []

    if outputs.get("console", False):
        handlers["console"] = {
            "class": "logging.StreamHandler",
            "level": settings.resolved_log_level(),
            "formatter": formatter_name,
            "filters": _handler_filters(),
        }
        handler_names.append("console")

    if outputs.get("file", False):
        handlers["file"] = {
            "class": "logging.handlers.RotatingFileHandler",
            "level": settings.resolved_log_level(),
            "filename": str(log_file_path),
            "maxBytes": _DEFAULT_MAX_BYTES,
            "backupCount": _DEFAULT_BACKUP_COUNT,
            "formatter": formatter_name,
            "filters": _handler_filters(),
        }
        handler_names.append("file")

    return handlers, handler_names


def build_logging_config(settings: ProjectSettings, log_file_path: Path) -> dict[str, Any]:
    """Return a dictConfig structure configured from :class:`ProjectSettings`."""

    formatter_name = _select_formatter(settings)
    handlers, handler_names = _build_handlers(settings, formatter_name, log_file_path)
    if not handler_names:
        raise RuntimeError("Logging configuration requires at least one handler")

    logging_config: dict[str, Any] = {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": _filter_config(settings),
        "formatters": {
            "console": {
                "format": "{levelname:<8} {asctime} {name}: {message} (request_id={request_id})",
                "style": "{",
                "datefmt": "%Y-%m-%d %H:%M:%S",
            },
            "json": {
                "()": "core.observability.logging.JsonFormatter",
                "datefmt": "%Y-%m-%dT%H:%M:%S%z",
            },
        },
        "handlers": handlers,
        "root": {
            "handlers": handler_names,
            "level": settings.resolved_log_level(),
        },
        "loggers": {
            "django": {
                "handlers": handler_names,
                "level": settings.resolved_log_level(),
                "propagate": False,
            },
            "core": {
                "handlers": handler_names,
                "level": settings.resolved_log_level(),
                "propagate": False,
            },
            "persona": {
                "handlers": handler_names,
                "level": settings.resolved_log_level(),
                "propagate": False,
            },
        },
    }

    return logging_config
