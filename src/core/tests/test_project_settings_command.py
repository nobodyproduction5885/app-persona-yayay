import io
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from django.conf import settings
from django.core.management import CommandError, call_command
from django.test import TestCase

from core.configuration import MetricsConfig, ProjectSettings, TracingConfig
from core.management.commands.project_settings import Command
from core.observability.metrics import MetricsState
from core.observability.tracing import TracingState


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


class ProjectSettingsCommandTests(TestCase):
    def setUp(self) -> None:
        self.metrics_state = make_metrics_state(enabled=True)
        self.tracing_state = make_tracing_state(enabled=True)
        self.extensions = [SimpleNamespace(name="ExtOne"), SimpleNamespace(name="ExtTwo")]

    def test_project_settings_table_masks_secrets(self) -> None:
        profile = ProjectSettings(
            debug=False,
            secret_key="super-secret",
            send_emails=False,
            metrics_enabled=False,
            metrics_endpoint_enabled=False,
            tracing_enabled=False,
        )
        with mock.patch(
            "core.management.commands.project_settings.load_settings", return_value=profile
        ):
            out = io.StringIO()
            call_command("project_settings", stdout=out)

        output = out.getvalue()
        self.assertIn("DEBUG", output)
        self.assertIn("SECRET_KEY", output)
        self.assertIn("cret", output)  # masked secret retains suffix
        self.assertIn("METRICS_ENABLED", output)
        self.assertIn("STATUS_METRICS", output)

    def test_project_settings_json_with_secrets(self) -> None:
        profile = ProjectSettings(
            debug=True,
            secret_key="super-secret",
            send_emails=True,
            metrics_enabled=True,
            metrics_endpoint_enabled=True,
            tracing_enabled=True,
            metrics_endpoint_auth_token="token",
            collectives_extensions=["pkg.Extension"],
        )
        with mock.patch(
            "core.management.commands.project_settings.load_settings", return_value=profile
        ), mock.patch(
            "core.management.commands.project_settings.getattr", 
            side_effect=lambda obj, name, default=None: default if name in ("METRICS_STATE", "TRACING_STATE", "REGISTERED_EXTENSIONS") else getattr(obj, name, default)
        ):
            out = io.StringIO()
            call_command("project_settings", "--format", "json", "--show-secrets", stdout=out)

        payload = json.loads(out.getvalue())
        self.assertEqual(payload["SECRET_KEY"], "super-secret")
        self.assertEqual(payload["METRICS_ENABLED"], True)
        self.assertIn("STATUS_METRICS", payload)
        self.assertEqual(payload["STATUS_METRICS"]["status"], "ok")

    def test_project_settings_schema_output(self) -> None:
        out = io.StringIO()
        call_command("project_settings", "--schema", stdout=out)
        schema = json.loads(out.getvalue())
        self.assertIn("$id", schema)
        self.assertIn("properties", schema)

    def test_project_settings_diff_without_drift(self) -> None:
        profile = ProjectSettings(
            debug=False,
            secret_key="super-secret",
            send_emails=True,
            metrics_enabled=True,
            metrics_endpoint_enabled=True,
            tracing_enabled=True,
            collectives_extensions=["pkg.Extension"],
        )
        with mock.patch("core.management.commands.project_settings.load_settings", return_value=profile):
            command = Command()
            summary = command._build_summary(profile, show_secrets=False)
            with tempfile.NamedTemporaryFile("w", delete=False, suffix=".json") as handle:
                baseline_path = Path(handle.name)
                json.dump(summary, handle)
            try:
                out = io.StringIO()
                call_command(
                    "project_settings",
                    "--diff",
                    str(baseline_path),
                    stdout=out,
                )
            finally:
                baseline_path.unlink(missing_ok=True)

        output = out.getvalue()
        self.assertIn("No configuration drift detected", output)

    def test_project_settings_diff_detects_drift(self) -> None:
        profile = ProjectSettings(
            debug=False,
            secret_key="super-secret",
            send_emails=True,
            metrics_enabled=True,
            metrics_endpoint_enabled=True,
            tracing_enabled=True,
            collectives_extensions=["pkg.Extension"],
        )
        with mock.patch("core.management.commands.project_settings.load_settings", return_value=profile):
            command = Command()
            summary = command._build_summary(profile, show_secrets=False)
            summary["DEBUG"] = True  # simulate drift
            with tempfile.NamedTemporaryFile("w", delete=False, suffix=".json") as handle:
                baseline_path = Path(handle.name)
                json.dump(summary, handle)
            out = io.StringIO()
            with self.assertRaises(CommandError):
                call_command(
                    "project_settings",
                    "--diff",
                    str(baseline_path),
                    stdout=out,
                )
            baseline_path.unlink(missing_ok=True)

        output = out.getvalue()
        self.assertIn("Configuration drift detected", output)
        self.assertIn("Key 'DEBUG' drifted", output)
