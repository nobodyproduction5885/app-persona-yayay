from __future__ import annotations

import os
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.http import HttpResponse
from django.test import RequestFactory
from django.test.utils import override_settings

from core.configuration import MetricsConfig
from core.observability import metrics_middleware, render_prometheus_metrics
from core.observability.metrics import (
    MetricsState,
    _build_registry,
    _resolve_route,
    current_state,
    init_metrics,
    metrics_enabled,
)
from core.observability.views import PrometheusMetricsView


@pytest.fixture(name="metrics_config")
def metrics_config_fixture(tmp_path):
    return MetricsConfig(
        enabled=True,
        service_name="yayay",
        default_labels={"env": "test"},
        endpoint_enabled=True,
        endpoint_path="/observability/metrics/",
        endpoint_auth_token="secret-token",
        multiprocess_mode="disabled",
        multiprocess_directory=None,
        include_runtime_metrics=False,
        request_duration_buckets=(0.25, 0.5, 1.0),
    )


@pytest.fixture(name="disabled_metrics_config")
def disabled_metrics_config_fixture():
    return MetricsConfig(
        enabled=False,
        service_name="yayay",
        default_labels={},
        endpoint_enabled=False,
        endpoint_path="/observability/metrics/",
        endpoint_auth_token=None,
        multiprocess_mode="disabled",
        multiprocess_directory=None,
        include_runtime_metrics=False,
        request_duration_buckets=(0.25, 0.5, 1.0),
    )


def _assert_no_cache_headers(response: HttpResponse) -> None:
    assert response["Cache-Control"] == "no-store"
    assert response["Pragma"] == "no-cache"
    assert response["Expires"] == "0"


def _reset_metrics():
    init_metrics(
        MetricsConfig(
            enabled=False,
            service_name="yayay",
            default_labels={},
            endpoint_enabled=False,
            endpoint_path="/observability/metrics/",
            endpoint_auth_token=None,
            multiprocess_mode="disabled",
            multiprocess_directory=None,
            include_runtime_metrics=False,
            request_duration_buckets=(0.25, 0.5, 1.0),
        )
    )


@pytest.fixture(autouse=True)
def reset_metrics_state():
    yield
    _reset_metrics()


def test_metrics_middleware_records_requests(metrics_config):
    state = init_metrics(metrics_config)
    middleware = metrics_middleware(lambda request: HttpResponse("ok"))

    request = RequestFactory().get("/api/v1/resource/1")
    # Mock resolver_match with proper attributes
    mock_match = SimpleNamespace()
    mock_match.view_name = "api:resource"
    mock_match.route = None
    request.resolver_match = mock_match  # type: ignore
    response = middleware(request)

    assert response.status_code == 200
    assert state.request_total is not None
    assert state.registry is not None
    value = state.registry.get_sample_value(
        "yayay_http_requests_total",
        labels={"method": "GET", "route": "api:resource", "status": "200", "env": "test"},
    )
    assert value == pytest.approx(1.0)


def test_metrics_middleware_handles_exceptions(metrics_config):
    state = init_metrics(metrics_config)
    middleware = metrics_middleware(lambda request: (_ for _ in ()).throw(RuntimeError("test error")))

    request = RequestFactory().get("/api/v1/resource/1")
    request.resolver_match = SimpleNamespace(view_name="api:resource", route=None)

    with pytest.raises(RuntimeError, match="test error"):
        middleware(request)

    # Should still record the failed request
    assert state.request_total is not None
    value = state.registry.get_sample_value(
        "yayay_http_requests_total",
        labels={"method": "GET", "route": "api:resource", "status": "500", "env": "test"},
    )
    assert value == pytest.approx(1.0)


def test_metrics_middleware_with_disabled_metrics(disabled_metrics_config):
    init_metrics(disabled_metrics_config)
    middleware = metrics_middleware(lambda request: HttpResponse("ok"))

    request = RequestFactory().get("/api/v1/resource/1")
    response = middleware(request)

    assert response.status_code == 200
    # Should not crash when metrics are disabled


def test_metrics_middleware_in_flight_tracking(metrics_config):
    state = init_metrics(metrics_config)
    middleware = metrics_middleware(lambda request: HttpResponse("ok"))

    request = RequestFactory().get("/api/v1/resource/1")
    request.resolver_match = SimpleNamespace(view_name="api:resource", route=None)

    # Check in-flight gauge
    assert state.request_in_flight is not None
    initial_value = state.registry.get_sample_value(
        "yayay_http_requests_in_flight", labels={"env": "test"}
    ) or 0

    response = middleware(request)

    # Should return to initial value after request
    final_value = state.registry.get_sample_value(
        "yayay_http_requests_in_flight", labels={"env": "test"}
    ) or 0
    assert final_value == initial_value


def test_metrics_middleware_in_flight_tracking_exception(metrics_config):
    state = init_metrics(metrics_config)
    middleware = metrics_middleware(lambda request: (_ for _ in ()).throw(RuntimeError("test error")))

    request = RequestFactory().get("/api/v1/resource/1")
    request.resolver_match = SimpleNamespace(view_name="api:resource", route=None)

    # Check in-flight gauge
    assert state.request_in_flight is not None
    initial_value = state.registry.get_sample_value(
        "yayay_http_requests_in_flight", labels={"env": "test"}
    ) or 0

    with pytest.raises(RuntimeError):
        middleware(request)

    # Should return to initial value even after exception
    final_value = state.registry.get_sample_value(
        "yayay_http_requests_in_flight", labels={"env": "test"}
    ) or 0
    assert final_value == initial_value


def test_route_resolution_variations():
    """Test different route resolution scenarios."""
    # With view_name
    request = RequestFactory().get("/api/v1/resource/1")
    request.resolver_match = SimpleNamespace(view_name="api:resource", route=None)
    assert _resolve_route(request) == "api:resource"

    # With route
    request = RequestFactory().get("/api/v1/resource/1")
    request.resolver_match = SimpleNamespace(view_name=None, route="api/v1/resource/{id}")
    assert _resolve_route(request) == "api/v1/resource/{id}"

    # With neither - should sanitize path
    request = RequestFactory().get("/api/v1/resource/123")
    request.resolver_match = None
    assert _resolve_route(request) == "/api/v1/resource/:id"

    # Root path
    request = RequestFactory().get("/")
    request.resolver_match = None
    assert _resolve_route(request) == "/"


def test_build_registry_disabled():
    config = MetricsConfig(
        enabled=False,
        service_name="test",
        default_labels={},
        endpoint_enabled=False,
        endpoint_path="/metrics/",
        endpoint_auth_token=None,
        multiprocess_mode="disabled",
        multiprocess_directory=None,
        include_runtime_metrics=False,
        request_duration_buckets=(0.25, 0.5, 1.0),
    )
    registry = _build_registry(config)
    assert registry is None


def test_build_registry_multiprocess_without_directory():
    config = MetricsConfig(
        enabled=True,
        service_name="test",
        default_labels={},
        endpoint_enabled=True,
        endpoint_path="/metrics/",
        endpoint_auth_token=None,
        multiprocess_mode="livesum",
        multiprocess_directory=None,  # This should cause an error
        include_runtime_metrics=False,
        request_duration_buckets=(0.25, 0.5, 1.0),
    )
    with pytest.raises(RuntimeError, match="Multiprocess metrics enabled but no directory configured"):
        _build_registry(config)


def test_build_registry_multiprocess_with_directory(tmp_path):
    config = MetricsConfig(
        enabled=True,
        service_name="test",
        default_labels={},
        endpoint_enabled=True,
        endpoint_path="/metrics/",
        endpoint_auth_token=None,
        multiprocess_mode="livesum",
        multiprocess_directory=tmp_path,
        include_runtime_metrics=False,
        request_duration_buckets=(0.25, 0.5, 1.0),
    )
    registry = _build_registry(config)
    assert registry is not None


def test_build_registry_with_runtime_metrics():
    config = MetricsConfig(
        enabled=True,
        service_name="test",
        default_labels={},
        endpoint_enabled=True,
        endpoint_path="/metrics/",
        endpoint_auth_token=None,
        multiprocess_mode="disabled",
        multiprocess_directory=None,
        include_runtime_metrics=True,
        request_duration_buckets=(0.25, 0.5, 1.0),
    )
    registry = _build_registry(config)
    assert registry is not None
    # Should have process and platform collectors


def test_init_metrics_disabled(disabled_metrics_config):
    state = init_metrics(disabled_metrics_config)
    assert not state.enabled
    assert state.registry is None
    assert state.request_total is None
    assert state.request_latency is None
    assert state.request_in_flight is None


def test_init_metrics_enabled(metrics_config):
    state = init_metrics(metrics_config)
    assert state.enabled
    assert state.registry is not None
    assert state.request_total is not None
    assert state.request_latency is not None
    assert state.request_in_flight is not None
    assert state.default_labels == {"env": "test"}


def test_current_state_uninitialized():
    # Reset global state
    import core.observability.metrics as metrics_module
    metrics_module._STATE = None

    with pytest.raises(RuntimeError, match="Metrics have not been initialised"):
        current_state()


def test_metrics_enabled_disabled(disabled_metrics_config):
    init_metrics(disabled_metrics_config)
    assert not metrics_enabled()


def test_metrics_enabled_endpoint_disabled(metrics_config):
    config = MetricsConfig(
        enabled=True,
        service_name="yayay",
        default_labels={"env": "test"},
        endpoint_enabled=False,  # This is the key difference
        endpoint_path="/observability/metrics/",
        endpoint_auth_token="secret-token",
        multiprocess_mode="disabled",
        multiprocess_directory=None,
        include_runtime_metrics=False,
        request_duration_buckets=(0.25, 0.5, 1.0),
    )
    init_metrics(config)
    assert not metrics_enabled()


def test_metrics_enabled_fully_enabled(metrics_config):
    init_metrics(metrics_config)
    assert metrics_enabled()


def test_metrics_state_properties():
    state = MetricsState(
        config=MetricsConfig(
            enabled=True,
            service_name="test",
            default_labels={"env": "test"},
            endpoint_enabled=True,
            endpoint_path="/metrics/",
            endpoint_auth_token=None,
            multiprocess_mode="disabled",
            multiprocess_directory=None,
            include_runtime_metrics=False,
            request_duration_buckets=(0.25, 0.5, 1.0),
        ),
        registry=None,
        request_total=None,
        request_latency=None,
        request_in_flight=None,
        default_labels={"env": "test"},
    )

    assert not state.enabled

    # Test disabled state
    with pytest.raises(RuntimeError, match="Metrics registry is not initialised"):
        state.metric_kwargs()


def test_labels_with_defaults():
    state = MetricsState(
        config=MetricsConfig(
            enabled=True,
            service_name="test",
            default_labels={"env": "test", "service": "yayay"},
            endpoint_enabled=True,
            endpoint_path="/metrics/",
            endpoint_auth_token=None,
            multiprocess_mode="disabled",
            multiprocess_directory=None,
            include_runtime_metrics=False,
            request_duration_buckets=(0.25, 0.5, 1.0),
        ),
        registry=None,
        request_total=None,
        request_latency=None,
        request_in_flight=None,
        default_labels={"env": "test", "service": "yayay"},
    )

    # Test merging labels
    result = state.labels_with_defaults(method="GET", route="/api")
    assert result == {"method": "GET", "route": "/api", "env": "test", "service": "yayay"}

    # Test with no defaults
    state.default_labels = None
    result = state.labels_with_defaults(method="GET", route="/api")
    assert result == {"method": "GET", "route": "/api"}


def test_render_prometheus_metrics_disabled(disabled_metrics_config):
    init_metrics(disabled_metrics_config)
    with pytest.raises(RuntimeError, match="Metrics are disabled"):
        render_prometheus_metrics()


def test_prometheus_view_enforces_token(metrics_config):
    init_metrics(metrics_config)
    view = PrometheusMetricsView.as_view()
    rf = RequestFactory()

    with override_settings(
        METRICS_EXPORT_ENABLED=True,
        METRICS_EXPORT_AUTH_TOKEN="secret-token",
        METRICS_EXPORT_PATH="/observability/metrics/",
    ):
        unauthorised = view(rf.get("/observability/metrics/"))
        assert unauthorised.status_code == 403

        authorised = view(
            rf.get("/observability/metrics/", HTTP_AUTHORIZATION="Bearer secret-token")
        )
        assert authorised.status_code == 200
        _assert_no_cache_headers(authorised)


def test_prometheus_payload_serialization(metrics_config):
    init_metrics(metrics_config)
    payload, content_type = render_prometheus_metrics()
    assert payload.startswith(b"# HELP")
    assert content_type.startswith("text/plain; version=")
    assert content_type.endswith("; charset=utf-8")
