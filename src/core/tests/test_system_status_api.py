import json
from datetime import datetime
from types import SimpleNamespace

from django.test import RequestFactory, SimpleTestCase

from core.configuration import MetricsConfig, ProjectSettings, TracingConfig
from core.observability.metrics import MetricsState
from core.observability.tracing import TracingState
from core.observability.views import SystemStatusView


def make_metrics_state(enabled: bool) -> MetricsState:
    config = MetricsConfig(
        enabled=enabled,
        service_name="yayay",
        default_labels={},
        endpoint_enabled=enabled,
        endpoint_path="/observability/metrics/",
        endpoint_auth_token=None,
        multiprocess_mode="disabled",
        multiprocess_directory=None,
        include_runtime_metrics=False,
        request_duration_buckets=(0.25, 1.0),
    )
    registry = object() if enabled else None
    return MetricsState(
        config=config,
        registry=registry,
        request_total=None,
        request_latency=None,
        request_in_flight=None,
        default_labels=None,
    )


def make_tracing_state(enabled: bool) -> TracingState:
    config = TracingConfig(
        enabled=enabled,
        service_name="yayay",
        service_namespace=None,
        environment=None,
        exporter_endpoint="https://otel.example.com" if enabled else None,
        exporter_timeout=5.0,
        exporter_headers={},
        instrument_django=True,
        sampler_ratio=0.5,
    )
    provider = object() if enabled else None
    return TracingState(
        config=config,
        provider=provider,
        instrumentor=None,
        span_processor=None,
    )


class SystemStatusAPITests(SimpleTestCase):
    def setUp(self) -> None:
        self.profile = ProjectSettings(
            debug=False,
            send_emails=True,
            metrics_enabled=True,
            metrics_endpoint_enabled=True,
            metrics_endpoint_auth_token=None,
            tracing_enabled=True,
            collectives_extensions=["pkg.Extension"],
        )
        self.metrics_state = make_metrics_state(enabled=True)
        self.tracing_state = make_tracing_state(enabled=True)
        self.extensions = [SimpleNamespace(name="ExtOne")]
        self.factory = RequestFactory()

    def test_system_status_endpoint_returns_serialised_payload(self) -> None:
        request = self.factory.get("/observability/system-status/")
        with self.settings(
            PROJECT_SETTINGS_PROFILE=self.profile,
            METRICS_STATE=self.metrics_state,
            TRACING_STATE=self.tracing_state,
            REGISTERED_EXTENSIONS=self.extensions,
        ):
            response = SystemStatusView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "no-store")
        payload = json.loads(response.content)
        datetime.fromisoformat(payload["generated_at"])
        self.assertIsInstance(payload["items"], list)
        keys = {item["key"] for item in payload["items"]}
        self.assertIn("metrics", keys)
        self.assertIn("extensions", keys)
        extensions_entry = next(item for item in payload["items"] if item["key"] == "extensions")
        self.assertEqual(extensions_entry["status"], "ok")
        self.assertIn("ExtOne", extensions_entry["description"])
