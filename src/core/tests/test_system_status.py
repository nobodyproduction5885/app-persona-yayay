from types import SimpleNamespace

from django.test import SimpleTestCase

from core.configuration import MetricsConfig, ProjectSettings, TracingConfig
from core.observability.metrics import MetricsState
from core.observability.tracing import TracingState
from core.services import build_system_status, system_status_to_payload


class SystemStatusTests(SimpleTestCase):
    def _make_metrics_state(
        self, *, enabled: bool, endpoint_enabled: bool, token: str | None
    ) -> MetricsState:
        config = MetricsConfig(
            enabled=enabled,
            service_name="yayay",
            default_labels={},
            endpoint_enabled=endpoint_enabled,
            endpoint_path="/observability/metrics/",
            endpoint_auth_token=token,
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

    def _make_tracing_state(self, *, enabled: bool, endpoint: str | None) -> TracingState:
        config = TracingConfig(
            enabled=enabled,
            service_name="yayay",
            service_namespace=None,
            environment=None,
            exporter_endpoint=endpoint,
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

    def test_build_system_status_reports_enabled_features(self) -> None:
        profile = ProjectSettings(
            debug=False,
            send_emails=True,
            metrics_enabled=True,
            metrics_endpoint_enabled=True,
            metrics_endpoint_auth_token="token",
            tracing_enabled=True,
            collectives_audit_max_age_minutes=45,
            collectives_extensions=["pkg.Extension"],
        )
        metrics_state = self._make_metrics_state(
            enabled=True, endpoint_enabled=True, token="secret"
        )
        tracing_state = self._make_tracing_state(enabled=True, endpoint="https://otel.example.com")
        extensions = [SimpleNamespace(name="Sample Extension")]

        status = build_system_status(profile, metrics_state, tracing_state, extensions)

        self.assertEqual(len(status.items), 10)
        values = {item.key: item for item in status.items}
        self.assertEqual(values["metrics"].status, "ok")
        self.assertIn("Endpoint:", values["metrics"].description)
        self.assertEqual(values["tracing"].status, "ok")
        self.assertIn("Sample Extension", values["extensions"].description)
        self.assertEqual(values["collectives_audit"].value, "45 minutes")

    def test_build_system_status_highlights_disabled_features(self) -> None:
        profile = ProjectSettings(
            debug=True,
            send_emails=False,
            metrics_enabled=False,
            metrics_endpoint_enabled=False,
            tracing_enabled=False,
            collectives_extensions=[],
        )
        metrics_state = self._make_metrics_state(enabled=False, endpoint_enabled=False, token=None)
        tracing_state = self._make_tracing_state(enabled=False, endpoint=None)

        status = build_system_status(profile, metrics_state, tracing_state, [])

        values = {item.key: item for item in status.items}
        self.assertEqual(values["debug"].status, "attention")
        self.assertEqual(values["emails"].status, "attention")
        self.assertEqual(values["metrics"].status, "attention")
        self.assertEqual(values["metrics_export"].status, "attention")
        self.assertEqual(values["tracing"].status, "attention")
        self.assertEqual(values["collectives_extensions"].value, "0")

    def test_system_status_serialises_to_payload(self) -> None:
        profile = ProjectSettings(
            debug=False,
            send_emails=True,
            metrics_enabled=True,
            metrics_endpoint_enabled=False,
            tracing_enabled=False,
        )
        metrics_state = self._make_metrics_state(enabled=True, endpoint_enabled=False, token=None)
        tracing_state = self._make_tracing_state(enabled=False, endpoint=None)

        status = build_system_status(profile, metrics_state, tracing_state, [])

        payload = status.to_payload()
        self.assertIn("generated_at", payload)
        # The ISO string should round-trip via datetime.fromisoformat
        from datetime import datetime  # local import to avoid module scope dependency

        datetime.fromisoformat(payload["generated_at"])
        self.assertIsInstance(payload["items"], list)
        first = payload["items"][0]
        self.assertIn("key", first)
        self.assertIn("status", first)

        via_helper = system_status_to_payload(status)
        self.assertEqual(payload, via_helper)

    def test_status_item_to_payload_omits_empty_description(self) -> None:
        from core.services.system_status import StatusItem

        item = StatusItem(key="test", label="Test", value="Enabled", status="ok", description=None)
        payload = item.to_payload()
        self.assertNotIn("description", payload)
        self.assertEqual(payload["key"], "test")
