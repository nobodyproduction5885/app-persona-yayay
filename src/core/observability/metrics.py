"""Prometheus metrics helpers and middleware for consistent instrumentation."""

from __future__ import annotations

import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from threading import RLock
from typing import Any

from django.http import HttpRequest, HttpResponse
from prometheus_client import (
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from prometheus_client.exposition import CONTENT_TYPE_LATEST

from core.configuration import MetricsConfig


@dataclass(slots=True)
class MetricsState:
    """Runtime state describing the active metrics registry."""

    config: MetricsConfig
    registry: CollectorRegistry | None
    request_total: Counter | None
    request_latency: Histogram | None
    request_in_flight: Gauge | None
    default_labels: dict[str, str] | None

    @property
    def enabled(self) -> bool:
        return self.registry is not None

    def metric_kwargs(self) -> dict[str, Any]:
        """Return common keyword arguments for new metrics instances."""

        if self.registry is None:
            raise RuntimeError("Metrics registry is not initialised")
        return {
            "registry": self.registry,
            "namespace": self.config.service_name.replace("-", "_"),
        }

    def labels_with_defaults(self, **labels: str) -> dict[str, str]:
        """Merge provided label values with configured defaults."""

        if self.default_labels:
            return {**labels, **self.default_labels}
        return labels


_STATE_LOCK = RLock()
_STATE: MetricsState | None = None
_PATH_SANITISER = re.compile(r"/\d+")


def _build_registry(config: MetricsConfig) -> CollectorRegistry | None:
    if not config.enabled:
        return None

    registry = CollectorRegistry(auto_describe=True)

    if config.multiprocess_mode != "disabled":
        if not config.multiprocess_directory:
            raise RuntimeError("Multiprocess metrics enabled but no directory configured.")
        directory = config.multiprocess_directory
        directory.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("PROMETHEUS_MULTIPROC_DIR", str(directory))
        from prometheus_client import multiprocess

        multiprocess.MultiProcessCollector(registry)

    if config.include_runtime_metrics:
        from prometheus_client import (
            platform_collector,
            process_collector,
        )

        process_collector.ProcessCollector(registry=registry)
        platform_collector.PlatformCollector(registry=registry)

    return registry


def init_metrics(config: MetricsConfig) -> MetricsState:
    """Initialise the metrics registry and built-in collectors."""

    global _STATE
    with _STATE_LOCK:
        registry = _build_registry(config)
        if registry is None:
            _STATE = MetricsState(
                config=config,
                registry=None,
                request_total=None,
                request_latency=None,
                request_in_flight=None,
                default_labels=config.default_labels or None,
            )
            return _STATE

        const_labels = config.default_labels or None
        extra_label_names = tuple(const_labels.keys()) if const_labels else ()
        namespace = config.service_name.replace("-", "_")
        request_total = Counter(
            "http_requests_total",
            "Number of HTTP requests processed.",
            labelnames=("method", "route", "status", *extra_label_names),
            registry=registry,
            namespace=namespace,
        )
        request_latency = Histogram(
            "http_request_duration_seconds",
            "Request duration in seconds.",
            labelnames=("method", "route", *extra_label_names),
            registry=registry,
            namespace=namespace,
            buckets=config.request_duration_buckets,
        )
        request_in_flight = Gauge(
            "http_requests_in_flight",
            "Count of in-flight HTTP requests.",
            labelnames=extra_label_names,
            registry=registry,
            namespace=namespace,
        )

        _STATE = MetricsState(
            config=config,
            registry=registry,
            request_total=request_total,
            request_latency=request_latency,
            request_in_flight=request_in_flight,
            default_labels=const_labels,
        )
        return _STATE


def current_state() -> MetricsState:
    """Return the active metrics state, initialising a disabled placeholder when needed."""

    global _STATE
    with _STATE_LOCK:
        if _STATE is None:
            raise RuntimeError("Metrics have not been initialised")
        return _STATE


def metrics_enabled() -> bool:
    state = current_state()
    return state.enabled and state.config.endpoint_enabled


def _resolve_route(request: HttpRequest) -> str:
    match = getattr(request, "resolver_match", None)
    if match and match.view_name:
        return match.view_name
    if match and match.route:
        return match.route
    return _PATH_SANITISER.sub("/:id", request.path or "/")


def _record_request(
    method: str,
    route: str,
    status: int,
    duration: float,
) -> None:
    state = current_state()
    if not state.enabled:
        return
    assert state.request_total is not None
    assert state.request_latency is not None
    total_labels = state.labels_with_defaults(
        method=method,
        route=route,
        status=str(status),
    )
    latency_labels = state.labels_with_defaults(method=method, route=route)
    state.request_total.labels(**total_labels).inc()
    state.request_latency.labels(**latency_labels).observe(duration)


def metrics_middleware(
    get_response: Callable[[HttpRequest], HttpResponse],
) -> Callable[[HttpRequest], HttpResponse]:
    """Return a middleware that captures per-request metrics."""

    def middleware(request: HttpRequest) -> HttpResponse:
        state = current_state()
        if not state.enabled:
            return get_response(request)

        route = _resolve_route(request)
        method = request.method or "UNKNOWN"
        start = time.perf_counter()

        if state.request_in_flight is not None:
            if state.default_labels:
                state.request_in_flight.labels(**state.default_labels).inc()
            else:
                state.request_in_flight.inc()

        try:
            response = get_response(request)
        except Exception:
            duration = time.perf_counter() - start
            _record_request(method, route, 500, duration)
            if state.request_in_flight is not None:
                if state.default_labels:
                    state.request_in_flight.labels(**state.default_labels).dec()
                else:
                    state.request_in_flight.dec()
            raise

        duration = time.perf_counter() - start
        status = getattr(response, "status_code", 200)
        _record_request(method, route, status, duration)
        if state.request_in_flight is not None:
            if state.default_labels:
                state.request_in_flight.labels(**state.default_labels).dec()
            else:
                state.request_in_flight.dec()
        return response

    return middleware


def render_prometheus_metrics() -> tuple[bytes, str]:
    """Return the serialized metrics payload and content type."""

    state = current_state()
    if not state.enabled:
        raise RuntimeError("Metrics are disabled")
    assert state.registry is not None
    payload = generate_latest(state.registry)
    return payload, CONTENT_TYPE_LATEST
