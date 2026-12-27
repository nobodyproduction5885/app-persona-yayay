"""Typed configuration loader for project settings."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence
from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
from json import JSONDecodeError
from pathlib import Path
from typing import Any, TYPE_CHECKING

import dj_database_url
from pydantic import BaseModel, Field, ValidationError, field_validator
from pydantic.fields import FieldInfo
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic_settings.sources import (
    DotEnvSettingsSource,
    EnvSettingsSource,
    PydanticBaseSettingsSource,
)

if TYPE_CHECKING:  # pragma: no cover - import for type checking only
    from core.extensions.discovery import ExtensionManifest

_DEFAULT_ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
_DEFAULT_NO_AUTH_PATHS = [
    "/users/login",
    "/users/signup",
    "/password_reset/password_reset",
    "/admin",
    "/static",
    "/terms",
    "/privacy",
    "/landing",
]
_DEFAULT_REDIS_URL = "redis://localhost:6379/0"
_DEFAULT_DURATION_BUCKETS = (0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)


@dataclass(frozen=True, slots=True)
class MetricsConfig:
    """Configuration values required to bootstrap the metrics subsystem."""

    enabled: bool
    service_name: str
    default_labels: dict[str, str]
    endpoint_enabled: bool
    endpoint_path: str
    endpoint_auth_token: str | None
    multiprocess_mode: str
    multiprocess_directory: Path | None
    include_runtime_metrics: bool
    request_duration_buckets: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class TracingConfig:
    """Configuration values required to bootstrap tracing."""

    enabled: bool
    service_name: str
    service_namespace: str | None
    environment: str | None
    exporter_endpoint: str | None
    exporter_timeout: float
    exporter_headers: dict[str, str]
    instrument_django: bool
    sampler_ratio: float


class _LenientEnvSettingsSource(EnvSettingsSource):
    """Parse comma-separated complex values without failing JSON decoding."""

    def decode_complex_value(self, field_name: str, field: FieldInfo, value: Any) -> Any:
        try:
            return super().decode_complex_value(field_name, field, value)
        except JSONDecodeError:
            return value


class _LenientDotEnvSettingsSource(DotEnvSettingsSource):
    """Dotenv source that tolerates comma-separated lists for complex types."""

    def decode_complex_value(self, field_name: str, field: FieldInfo, value: Any) -> Any:
        try:
            return super().decode_complex_value(field_name, field, value)
        except JSONDecodeError:
            return value


class EmailSettings(BaseModel):
    """Structured email configuration derived from the environment."""

    backend: str
    host: str | None = None
    port: int | None = None
    use_tls: bool | None = None
    host_user: str | None = None
    host_password: str | None = None
    default_from_email: str | None = None

    def as_django_kwargs(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "EMAIL_BACKEND": self.backend,
        }
        optional_fields = {
            "EMAIL_HOST": self.host,
            "EMAIL_PORT": self.port,
            "EMAIL_USE_TLS": self.use_tls,
            "EMAIL_HOST_USER": self.host_user,
            "EMAIL_HOST_PASSWORD": self.host_password,
            "DEFAULT_FROM_EMAIL": self.default_from_email,
        }
        data.update({key: value for key, value in optional_fields.items() if value is not None})
        return data


class ProjectSettings(BaseSettings):
    """Application settings backed by environment variables."""

    model_config = SettingsConfigDict(env_prefix="", extra="ignore", case_sensitive=False)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        lenient_env = _LenientEnvSettingsSource(
            settings_cls=settings_cls,
            case_sensitive=env_settings.case_sensitive,
            env_prefix=env_settings.env_prefix,
            env_nested_delimiter=env_settings.env_nested_delimiter,
            env_ignore_empty=env_settings.env_ignore_empty,
            env_parse_none_str=env_settings.env_parse_none_str,
            env_parse_enums=env_settings.env_parse_enums,
        )
        lenient_dotenv = _LenientDotEnvSettingsSource(
            settings_cls=settings_cls,
            env_file=getattr(dotenv_settings, "env_file", None),
            env_file_encoding=getattr(dotenv_settings, "env_file_encoding", None),
            case_sensitive=dotenv_settings.case_sensitive,
            env_prefix=dotenv_settings.env_prefix,
            env_nested_delimiter=dotenv_settings.env_nested_delimiter,
            env_ignore_empty=dotenv_settings.env_ignore_empty,
            env_parse_none_str=dotenv_settings.env_parse_none_str,
            env_parse_enums=dotenv_settings.env_parse_enums,
        )
        return init_settings, lenient_env, lenient_dotenv, file_secret_settings

    debug: bool = True
    secret_key: str | None = None
    allowed_hosts: list[str] = Field(default_factory=lambda: list(_DEFAULT_ALLOWED_HOSTS))
    send_emails: bool = True
    database_url: str | None = None
    cache_url: str | None = None
    redis_url: str | None = None
    celery_broker_url: str | None = None
    celery_result_backend: str | None = None
    enable_debug_toolbar: bool | None = None
    session_cookie_secure: bool | None = None
    session_cookie_samesite: str | None = "Lax"
    csrf_cookie_secure: bool | None = None
    csrf_cookie_samesite: str | None = "Lax"
    no_auth_paths: list[str] = Field(default_factory=lambda: list(_DEFAULT_NO_AUTH_PATHS))
    email_backend: str | None = None
    email_host: str | None = None
    email_port: int | None = None
    email_use_tls: bool | None = None
    email_host_user: str | None = None
    email_host_password: str | None = None
    default_from_email: str | None = None
    log_directory: str | None = None
    log_level: str = "INFO"
    log_format: str = "console"
    log_to_console: bool = True
    log_to_file: bool = True
    log_request_id_header: str = "X-Request-ID"
    google_maps_api_key: str | None = None
    metrics_enabled: bool = True
    metrics_service_name: str = "yayay"
    metrics_default_labels: dict[str, str] = Field(default_factory=dict)
    metrics_endpoint_enabled: bool = True
    metrics_endpoint_path: str = "/observability/metrics/"
    metrics_endpoint_auth_token: str | None = None
    metrics_multiprocess_mode: str = "disabled"
    metrics_multiprocess_directory: str | None = None
    metrics_include_runtime_metrics: bool = True
    metrics_request_duration_buckets: list[float] = Field(
        default_factory=lambda: list(_DEFAULT_DURATION_BUCKETS)
    )
    tracing_enabled: bool = False
    tracing_service_name: str = "yayay"
    tracing_service_namespace: str | None = None
    tracing_environment: str | None = None
    tracing_exporter_endpoint: str | None = None
    tracing_exporter_timeout: float = 5.0
    tracing_exporter_headers: dict[str, str] = Field(default_factory=dict)
    tracing_instrument_django: bool = True
    tracing_sampler_ratio: float = 0.1
    extensions: list[str] = Field(default_factory=list)
    extensions_disable: list[str] = Field(default_factory=list)
    extensions_autodiscover: bool = True
    extensions_entrypoint_group: str | None = "yayay.extensions"
    collectives_audit_max_age_minutes: int = 60
    collectives_extensions: list[str] = Field(
        default_factory=lambda: [
            "collectives.extensions.plugins.audit_latency.CollectiveAuditLatencyExtension"
        ]
    )
    collectives_extensions_disable: list[str] = Field(default_factory=list)
    collectives_extensions_autodiscover: bool = False
    collectives_extensions_entrypoint_group: str | None = "yayay.collectives"

    @field_validator("allowed_hosts", "no_auth_paths", mode="before")
    @classmethod
    def _split_csv(cls, value: Any) -> Any:
        if isinstance(value, str):
            items = [item.strip() for item in value.split(",") if item.strip()]
            return items
        return value

    @field_validator("session_cookie_samesite", "csrf_cookie_samesite", mode="after")
    @classmethod
    def _validate_samesite(cls, value: str | None) -> str | None:
        if value is None:
            return None
        allowed = {"Lax", "Strict", "None"}
        normalized = value.capitalize()
        if normalized not in allowed:
            raise ValueError("Cookie SameSite must be one of Lax, Strict, or None")
        return normalized

    @field_validator("log_level", mode="after")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        normalized = value.upper()
        level_names = {
            name for name, _ in logging.getLevelNamesMapping().items() if isinstance(name, str)
        }
        if normalized not in level_names:
            raise ValueError("Log level must be a standard logging level name")
        return normalized

    @field_validator("log_format", mode="after")
    @classmethod
    def _normalize_log_format(cls, value: str) -> str:
        normalized = value.strip().lower()
        allowed = {"console", "json"}
        if normalized not in allowed:
            raise ValueError("Log format must be either 'console' or 'json'")
        return normalized

    @field_validator("log_request_id_header", mode="after")
    @classmethod
    def _normalize_request_id_header(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Request ID header cannot be empty")
        return normalized

    @field_validator("metrics_default_labels", "tracing_exporter_headers", mode="before")
    @classmethod
    def _parse_mapping(cls, value: Any) -> Any:
        if isinstance(value, str):
            parsed: dict[str, str] = {}
            for chunk in value.split(","):
                if not chunk.strip():
                    continue
                if "=" not in chunk:
                    raise ValueError("Mapping entries must be formatted as key=value")
                key, raw = chunk.split("=", 1)
                parsed[key.strip()] = raw.strip()
            return parsed
        return value

    @field_validator("extensions", "extensions_disable", mode="before")
    @classmethod
    def _parse_extension_list(cls, value: Any) -> Any:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("metrics_endpoint_auth_token", "tracing_exporter_endpoint", mode="after")
    @classmethod
    def _empty_string_to_none(cls, value: str | None) -> str | None:
        if value == "":
            return None
        return value

    @field_validator("metrics_endpoint_path", mode="after")
    @classmethod
    def _normalize_metrics_path(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Metrics endpoint path cannot be empty")
        if not normalized.startswith("/"):
            normalized = f"/{normalized}"
        if not normalized.endswith("/"):
            normalized = f"{normalized}/"
        return normalized

    @field_validator("metrics_multiprocess_mode", mode="after")
    @classmethod
    def _validate_multiprocess_mode(cls, value: str) -> str:
        normalized = value.strip().lower()
        allowed = {"disabled", "gunicorn", "multiprocess"}
        if normalized not in allowed:
            raise ValueError(
                "Metrics multiprocess mode must be disabled, gunicorn, or multiprocess"
            )
        return normalized

    @field_validator("metrics_request_duration_buckets", mode="before")
    @classmethod
    def _parse_buckets(cls, value: Any) -> Any:
        if isinstance(value, str):
            buckets: list[float] = []
            for chunk in value.split(","):
                chunk = chunk.strip()
                if not chunk:
                    continue
                buckets.append(float(chunk))
            return buckets
        if isinstance(value, tuple):
            return [float(chunk) for chunk in value]
        return value

    @field_validator("metrics_request_duration_buckets", mode="after")
    @classmethod
    def _validate_buckets(cls, value: list[float] | tuple[float, ...]) -> list[float]:
        buckets = sorted(float(bucket) for bucket in value if bucket > 0)
        return buckets or list(_DEFAULT_DURATION_BUCKETS)

    @field_validator("tracing_sampler_ratio", mode="after")
    @classmethod
    def _validate_sampler(cls, value: float) -> float:
        if not 0 < value <= 1:
            raise ValueError("Tracing sampler ratio must be within (0, 1]")
        return value

    def resolved_secret_key(self, *, running_tests: bool = False) -> str:
        if self.secret_key:
            return self.secret_key
        if running_tests:
            return "test-secret-key"
        if self.debug:
            return "development-secret-key"
        from django.core.exceptions import ImproperlyConfigured

        raise ImproperlyConfigured("SECRET_KEY environment variable must be set.")

    @property
    def allowed_hosts_resolved(self) -> list[str]:
        hosts = [host for host in self.allowed_hosts if host]
        return hosts or list(_DEFAULT_ALLOWED_HOSTS)

    @property
    def no_auth_paths_resolved(self) -> list[str]:
        return [path if path.startswith("/") else f"/{path}" for path in self.no_auth_paths]

    def use_debug_toolbar(self) -> bool:
        if self.enable_debug_toolbar is not None:
            return self.enable_debug_toolbar
        return self.debug

    def resolved_session_cookie_secure(self) -> bool:
        if self.session_cookie_secure is not None:
            return self.session_cookie_secure
        return not self.debug

    def resolved_csrf_cookie_secure(self) -> bool:
        if self.csrf_cookie_secure is not None:
            return self.csrf_cookie_secure
        return not self.debug

    def cache_settings(self) -> dict[str, Any]:
        cache_location = self.cache_url or self.redis_url
        if not cache_location:
            return {
                "default": {
                    "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                }
            }
        return {
            "default": {
                "BACKEND": "django_redis.cache.RedisCache",
                "LOCATION": cache_location,
                "OPTIONS": {
                    "CLIENT_CLASS": "django_redis.client.DefaultClient",
                },
            }
        }

    def resolved_celery_broker(self) -> str:
        return self.celery_broker_url or self.redis_url or _DEFAULT_REDIS_URL

    def resolved_celery_backend(self) -> str:
        return self.celery_result_backend or self.redis_url or _DEFAULT_REDIS_URL

    def email_settings(self) -> EmailSettings:
        if self.debug or not self.send_emails:
            return EmailSettings(backend="django.core.mail.backends.console.EmailBackend")
        backend = self.email_backend or "django.core.mail.backends.smtp.EmailBackend"
        return EmailSettings(
            backend=backend,
            host=self.email_host,
            port=self.email_port,
            use_tls=self.email_use_tls,
            host_user=self.email_host_user,
            host_password=self.email_host_password,
            default_from_email=self.default_from_email,
        )

    def log_file_path(self, base_dir: Path) -> Path:
        """Resolve the log file destination, expanding user paths and relatives."""

        if self.log_directory:
            directory = Path(self.log_directory).expanduser()
            if not directory.is_absolute():
                directory = (base_dir / directory).resolve()
        else:
            directory = base_dir
        directory.mkdir(parents=True, exist_ok=True)
        return directory / "debug.log"

    def resolved_log_level(self) -> str:
        """Return the normalized logging level name."""

        return self.log_level

    def resolved_log_format(self) -> str:
        """Return the normalized log format identifier (``console`` or ``json``)."""

        return self.log_format

    def logging_outputs(self) -> dict[str, bool]:
        """Return enabled logging sinks keyed by ``console`` and ``file``."""

        return {"console": self.log_to_console, "file": self.log_to_file}

    def request_id_header(self) -> str:
        """Return the HTTP header name used to propagate request identifiers."""

        return self.log_request_id_header

    def metrics_config(self, base_dir: Path) -> MetricsConfig:
        """Return the metrics bootstrap configuration."""

        directory: Path | None = None
        if self.metrics_multiprocess_directory:
            directory = Path(self.metrics_multiprocess_directory).expanduser()
            if not directory.is_absolute():
                directory = (base_dir / directory).resolve()

        return MetricsConfig(
            enabled=self.metrics_enabled,
            service_name=self.metrics_service_name,
            default_labels=dict(self.metrics_default_labels),
            endpoint_enabled=self.metrics_endpoint_enabled,
            endpoint_path=self.metrics_endpoint_path,
            endpoint_auth_token=self.metrics_endpoint_auth_token,
            multiprocess_mode=self.metrics_multiprocess_mode,
            multiprocess_directory=directory,
            include_runtime_metrics=self.metrics_include_runtime_metrics,
            request_duration_buckets=tuple(self.metrics_request_duration_buckets),
        )

    def tracing_config(self) -> TracingConfig:
        """Return the tracing bootstrap configuration."""

        return TracingConfig(
            enabled=self.tracing_enabled,
            service_name=self.tracing_service_name,
            service_namespace=self.tracing_service_namespace,
            environment=self.tracing_environment,
            exporter_endpoint=self.tracing_exporter_endpoint,
            exporter_timeout=self.tracing_exporter_timeout,
            exporter_headers=dict(self.tracing_exporter_headers),
            instrument_django=self.tracing_instrument_django,
            sampler_ratio=self.tracing_sampler_ratio,
        )

    def _extension_disabled(self, value: str, disabled: set[str]) -> bool:
        return value.lower() in disabled

    def active_extensions(self) -> list[ExtensionManifest]:
        """Return manifests for enabled extensions including entry-point discoveries."""

        from core.extensions.discovery import (
            discover_entry_point_manifests,
            manifest_from_import_path,
        )

        disabled = {entry.lower() for entry in self.extensions_disable}
        manifests: dict[str, ExtensionManifest] = {}
        order: list[str] = []

        def skip(manifest: ExtensionManifest) -> bool:
            if self._extension_disabled(manifest.import_path, disabled):
                return True
            label = manifest.label.lower()
            if label in disabled:
                return True
            if manifest.entry_point and manifest.entry_point.lower() in disabled:
                return True
            return False

        for path in self.extensions:
            manifest = manifest_from_import_path(path)
            if skip(manifest):
                continue
            manifests[manifest.import_path] = manifest
            order.append(manifest.import_path)

        if self.extensions_autodiscover and self.extensions_entrypoint_group:
            discovered = discover_entry_point_manifests(self.extensions_entrypoint_group)
            for manifest in discovered:
                if skip(manifest):
                    continue
                existing = manifests.get(manifest.import_path)
                if existing is not None:
                    manifest = manifest.merged_with(existing)
                manifests[manifest.import_path] = manifest
                if existing is None:
                    order.append(manifest.import_path)

        return [manifests[import_path] for import_path in order]

    def extension_import_paths(self) -> list[str]:
        """Return the import paths for enabled extensions."""

        return [manifest.import_path for manifest in self.active_extensions()]

    def active_collective_extensions(self) -> list[ExtensionManifest]:
        """Return manifests for enabled collectives extensions."""

        from core.extensions.discovery import (
            discover_entry_point_manifests,
            manifest_from_import_path,
        )

        disabled = {entry.lower() for entry in self.collectives_extensions_disable}
        manifests: dict[str, ExtensionManifest] = {}
        order: list[str] = []

        def skip(manifest: ExtensionManifest) -> bool:
            if manifest.import_path.lower() in disabled:
                return True
            label = manifest.label.lower()
            if label in disabled:
                return True
            if manifest.entry_point and manifest.entry_point.lower() in disabled:
                return True
            return False

        for path in self.collectives_extensions:
            manifest = manifest_from_import_path(path)
            if skip(manifest):
                continue
            manifests[manifest.import_path] = manifest
            order.append(manifest.import_path)

        if (
            self.collectives_extensions_autodiscover
            and self.collectives_extensions_entrypoint_group
        ):
            discovered = discover_entry_point_manifests(
                self.collectives_extensions_entrypoint_group
            )
            for manifest in discovered:
                if skip(manifest):
                    continue
                existing = manifests.get(manifest.import_path)
                if existing is not None:
                    manifest = manifest.merged_with(existing)
                manifests[manifest.import_path] = manifest
                if existing is None:
                    order.append(manifest.import_path)

        return [manifests[import_path] for import_path in order]

    def collectives_extension_import_paths(self) -> list[str]:
        """Return import paths for enabled collectives extensions."""

        return [manifest.import_path for manifest in self.active_collective_extensions()]

    def database_config(self, base_dir: Path, *, conn_max_age: int = 600) -> dict[str, Any]:
        """Return a Django DATABASES mapping derived from the configured URL."""

        return build_database_config(
            self.database_url,
            base_dir,
            conn_max_age=conn_max_age,
        )


def _env_file_candidates(base_dir: Path | None) -> Sequence[Path]:
    candidates: list[Path] = []
    search_roots: Iterable[Path] = []
    if base_dir:
        search_roots = [base_dir]
    else:
        search_roots = [Path.cwd()]
    for root in search_roots:
        for name in (".env.development", ".env"):
            candidate = root / name
            if candidate.exists():
                candidates.append(candidate)
    return candidates


@lru_cache
def load_settings(base_dir: Path | None = None) -> ProjectSettings:
    env_files = _env_file_candidates(base_dir)
    kwargs: dict[str, Any] = {}
    if env_files:
        # Reverse the list so later files (.env.development) override earlier ones (.env)
        # Pydantic-settings loads files in order, with later values overriding earlier ones
        kwargs["_env_file"] = list(reversed(env_files))
    try:
        return ProjectSettings(**kwargs)
    except ValidationError as exc:
        raise RuntimeError(f"Invalid configuration: {exc}") from exc


@lru_cache
def _project_settings_json_schema_cached() -> dict[str, Any]:
    schema = ProjectSettings.model_json_schema()
    schema["$id"] = "https://yayay.dev/schema/project-settings.json"
    schema["title"] = "Project Settings"
    properties = schema.get("properties", {})
    for field_name, definition in properties.items():
        env_name = field_name.upper()
        existing = definition.get("x-environment")
        if existing is None:
            definition["x-environment"] = [env_name]
        elif env_name not in existing:
            definition["x-environment"] = sorted([*existing, env_name])
        else:
            definition["x-environment"] = list(existing)
    return schema


def project_settings_json_schema() -> dict[str, Any]:
    """Return a JSON Schema describing :class:`ProjectSettings` for automation tooling.

    A deep copy is returned so callers can mutate the schema without affecting
    future calls.
    """

    return deepcopy(_project_settings_json_schema_cached())


def build_database_config(
    database_url: str | None,
    base_dir: Path,
    *,
    conn_max_age: int = 600,
) -> dict[str, Any]:
    """Parse the database URL and build a Django ``DATABASES`` mapping.

    The helper mirrors Django's default sqlite fallback while allowing callers to
    override the connection max age for pooled databases. A shallow copy of the
    parsed settings is returned so downstream mutation cannot affect subsequent
    calls.
    """

    default_url = database_url or f"sqlite:///{(base_dir / 'db.sqlite3').resolve()}"
    parsed = dj_database_url.parse(default_url, conn_max_age=conn_max_age)
    return {"default": {**parsed}}
