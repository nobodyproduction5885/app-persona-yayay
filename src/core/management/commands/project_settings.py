"""Management command for inspecting the active project settings profile."""

from __future__ import annotations

import importlib
import json
from collections import OrderedDict
from pathlib import Path
from typing import Any, cast

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core.configuration import load_settings, project_settings_json_schema
from core.services import build_system_status


def _mask(value: Any, *, show_secrets: bool, keep: int = 4) -> Any:
    """Mask secret values unless ``show_secrets`` is True."""

    if show_secrets:
        return value
    if value in (None, ""):
        return value
    text = str(value)
    if len(text) <= keep:
        return "*" * len(text)
    return f"{'*' * (len(text) - keep)}{text[-keep:]}"


def _stringify(value: Any) -> str:
    if isinstance(value, bool):
        return "True" if value else "False"
    if value is None:
        return "None"
    if isinstance(value, list | tuple | set):
        return ", ".join(str(item) for item in value)
    return str(value)


class Command(BaseCommand):
    help = "Display the resolved project settings profile with optional schema output."

    def add_arguments(self, parser) -> None:  # pragma: no cover - argument wiring is declarative
        parser.add_argument(
            "--format",
            choices=("table", "json", "yaml"),
            default="table",
            help="Output format for configuration summary (default: table).",
        )
        parser.add_argument(
            "--output",
            type=Path,
            help="Optional file to write output to instead of stdout.",
        )
        parser.add_argument(
            "--show-secrets",
            action="store_true",
            help="Display secret values such as SECRET_KEY and passwords.",
        )
        parser.add_argument(
            "--schema",
            action="store_true",
            help="Emit the ProjectSettings JSON schema and exit.",
        )
        parser.add_argument(
            "--diff",
            type=Path,
            help="Compare against a stored JSON/YAML baseline and fail on drift.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        fmt: str = options["format"]
        output_path: Path | None = options.get("output")
        show_secrets: bool = options.get("show_secrets", False)
        schema_only: bool = options.get("schema", False)
        diff_path: Path | None = options.get("diff")

        if schema_only:
            schema = project_settings_json_schema()
            self._write_output(json.dumps(schema, indent=2), output_path)
            return

        base_dir = Path(getattr(settings, "BASE_DIR", Path.cwd()))
        profile = load_settings(base_dir)
        summary = self._build_summary(profile, show_secrets)

        if diff_path:
            baseline = self._load_baseline(diff_path)
            drift = self._diff_summaries(baseline, summary)
        else:
            drift = None

        if fmt == "json":
            payload = json.dumps(summary, indent=2)
        elif fmt == "yaml":
            try:
                yaml = importlib.import_module("yaml")
            except Exception as exc:  # pragma: no cover - optional dependency path
                raise CommandError("PyYAML is required for --format yaml") from exc
            payload = cast(Any, yaml).safe_dump(summary, sort_keys=False)
        else:
            payload = self._render_table(summary)

        self._write_output(payload, output_path)

        if drift is not None:
            if drift:
                self.stdout.write("")
                self.stdout.write(self.style.WARNING("Configuration drift detected:"))
                for line in drift:
                    self.stdout.write(f" - {line}")
                raise CommandError("Configuration drift detected")
            self.stdout.write(self.style.SUCCESS("No configuration drift detected."))

    def _build_summary(self, profile, show_secrets: bool) -> OrderedDict[str, Any]:
        summary: OrderedDict[str, Any] = OrderedDict()

        summary["DEBUG"] = profile.debug
        if profile.secret_key:
            summary["SECRET_KEY"] = _mask(profile.secret_key, show_secrets=show_secrets)
        else:
            summary["SECRET_KEY"] = "<generated>" if profile.debug else "<unset>"
        summary["ALLOWED_HOSTS"] = profile.allowed_hosts_resolved
        database_config = profile.database_config(Path(settings.BASE_DIR))
        db_settings = database_config.get("default", {})
        summary["DATABASE_ENGINE"] = db_settings.get("ENGINE", "")
        summary["DATABASE_URL"] = _mask(profile.database_url, show_secrets=show_secrets)
        cache_config = profile.cache_settings()
        summary["CACHE_BACKEND"] = cache_config.get("default", {}).get("BACKEND", "")
        summary["SEND_EMAILS"] = profile.send_emails
        email_config = profile.email_settings()
        summary["EMAIL_BACKEND"] = email_config.backend
        summary["EMAIL_HOST"] = email_config.host
        summary["EMAIL_USER"] = _mask(email_config.host_user, show_secrets=show_secrets)
        summary["CELERY_BROKER"] = _mask(
            profile.resolved_celery_broker(), show_secrets=show_secrets
        )
        summary["CELERY_BACKEND"] = _mask(
            profile.resolved_celery_backend(), show_secrets=show_secrets
        )

        metrics_state = getattr(settings, "METRICS_STATE", None)
        tracing_state = getattr(settings, "TRACING_STATE", None)
        extensions = getattr(settings, "REGISTERED_EXTENSIONS", ())
        
        if metrics_state is None or tracing_state is None:
            # During testing or when settings are not fully loaded, create dummy states
            from core.observability.metrics import MetricsState, MetricsConfig
            from core.observability.tracing import TracingState, TracingConfig
            
            metrics_config = MetricsConfig(
                enabled=profile.metrics_enabled,
                service_name="yayay",
                default_labels={},
                endpoint_enabled=profile.metrics_endpoint_enabled,
                endpoint_path="/observability/metrics/",
                endpoint_auth_token=None,
                multiprocess_mode="disabled",
                multiprocess_directory=None,
                include_runtime_metrics=False,
                request_duration_buckets=(0.25, 1.0),
            )
            metrics_state = MetricsState(
                config=metrics_config,
                registry=object() if profile.metrics_enabled else None,
                request_total=None,
                request_latency=None,
                request_in_flight=None,
                default_labels=None,
            )
            
            tracing_config = TracingConfig(
                enabled=profile.tracing_enabled,
                service_name="yayay",
                service_namespace=None,
                environment=None,
                exporter_endpoint=None,
                exporter_timeout=5.0,
                exporter_headers={},
                instrument_django=True,
                sampler_ratio=0.5,
            )
            tracing_state = TracingState(
                config=tracing_config,
                provider=None,
                instrumentor=None,
                span_processor=None,
            )
        status = build_system_status(profile, metrics_state, tracing_state, extensions)

        summary["METRICS_ENABLED"] = profile.metrics_enabled
        summary["METRICS_EXPORT_ENABLED"] = profile.metrics_endpoint_enabled
        summary["TRACING_ENABLED"] = tracing_state.enabled
        summary["EXTENSIONS"] = [handle.name for handle in extensions]
        summary["COLLECTIVES_EXTENSIONS"] = profile.collectives_extension_import_paths()
        summary["COLLECTIVES_AUDIT_MAX_AGE_MINUTES"] = profile.collectives_audit_max_age_minutes

        for item in status.items:
            summary[f"STATUS_{item.key.upper()}"] = {
                "value": item.value,
                "status": item.status,
                "description": item.description,
            }

        return summary

    def _render_table(self, summary: OrderedDict[str, Any]) -> str:
        key_width = max(len(key) for key in summary)
        lines = []
        for key, value in summary.items():
            lines.append(f"{key.ljust(key_width)} : {_stringify(value)}")
        return "\n".join(lines)

    def _write_output(self, payload: str, output_path: Path | None) -> None:
        if output_path:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(payload, encoding="utf-8")
            self.stdout.write(self.style.SUCCESS(f"Wrote configuration output to {output_path}"))
        else:
            self.stdout.write(payload)

    def _load_baseline(self, path: Path) -> dict[str, Any]:
        if not path.exists():
            raise CommandError(f"Baseline file {path} does not exist")

        suffix = path.suffix.lower()
        try:
            data_text = path.read_text(encoding="utf-8")
        except OSError as exc:  # pragma: no cover - defensive around IO issues
            raise CommandError(f"Unable to read baseline file {path}: {exc}") from exc

        if suffix in {".yaml", ".yml"}:
            try:
                yaml = importlib.import_module("yaml")
            except Exception as exc:  # pragma: no cover - optional dependency path
                raise CommandError("PyYAML is required to read YAML baselines") from exc
            data = cast(Any, yaml).safe_load(data_text)
        elif suffix == ".json":
            data = json.loads(data_text)
        else:
            raise CommandError("Baseline file must be JSON or YAML")

        if not isinstance(data, dict):
            raise CommandError("Baseline file must contain a mapping of settings keys")
        return data

    def _diff_summaries(
        self, baseline: dict[str, Any], current: OrderedDict[str, Any]
    ) -> list[str]:
        messages: list[str] = []
        baseline_keys = set(baseline.keys())
        current_keys = set(current.keys())

        for key in sorted(baseline_keys - current_keys):
            messages.append(f"Key '{key}' missing from runtime configuration")
        for key in sorted(current_keys - baseline_keys):
            messages.append(f"Key '{key}' added in runtime configuration: {_stringify(current[key])}")
        for key in sorted(baseline_keys & current_keys):
            if baseline[key] != current[key]:
                expected = _stringify(baseline[key])
                actual = _stringify(current[key])
                messages.append(
                    f"Key '{key}' drifted: expected {expected} but found {actual}"
                )
        return messages
