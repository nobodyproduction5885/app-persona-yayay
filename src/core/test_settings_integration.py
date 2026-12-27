"""Integration tests for settings behavior and .env file loading.

These tests validate that:
1. .env file preloading works correctly
2. pydantic settings behavior is correct across different environments
3. File priority (.env.development > .env) works as expected
4. Environment variables override file-based settings
5. Settings caching behaves correctly
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from unittest import mock

from django.core.exceptions import ImproperlyConfigured
from django.test import TestCase

from core.configuration import ProjectSettings, _env_file_candidates, load_settings


class EnvFileLoadingTests(TestCase):
    """Test .env file discovery and loading behavior."""

    def test_env_file_candidates_finds_env_development_first(self):
        """Test that .env.development is prioritized over .env."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir)

            # Create both files
            env_dev = base_dir / ".env.development"
            env_dev.write_text("DEBUG=true\n")

            env_file = base_dir / ".env"
            env_file.write_text("DEBUG=false\n")

            candidates = _env_file_candidates(base_dir)

            # Should find both files with .env.development first
            self.assertEqual(len(candidates), 2)
            self.assertEqual(candidates[0].name, ".env.development")
            self.assertEqual(candidates[1].name, ".env")

    def test_env_file_candidates_finds_only_env_when_development_missing(self):
        """Test that .env is found when .env.development doesn't exist."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir)

            # Create only .env file
            env_file = base_dir / ".env"
            env_file.write_text("DEBUG=false\n")

            candidates = _env_file_candidates(base_dir)

            # Should find only .env
            self.assertEqual(len(candidates), 1)
            self.assertEqual(candidates[0].name, ".env")

    def test_env_file_candidates_returns_empty_when_no_files_exist(self):
        """Test that empty list is returned when no .env files exist."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir)

            candidates = _env_file_candidates(base_dir)

            # Should return empty list
            self.assertEqual(len(candidates), 0)

    def test_env_file_candidates_uses_cwd_when_base_dir_none(self):
        """Test that current working directory is used when base_dir is None."""
        with mock.patch("core.configuration.Path.cwd") as mock_cwd:
            mock_dir = Path("/mock/dir")
            mock_cwd.return_value = mock_dir

            # Mock the exists method to return False for all files
            with mock.patch.object(Path, "exists", return_value=False):
                _env_file_candidates(None)

            # Should have attempted to check in cwd
            mock_cwd.assert_called_once()


class SettingsLoadingIntegrationTests(TestCase):
    """Test integration of settings loading with .env files."""

    def test_load_settings_reads_from_env_development_file(self):
        """Test that settings are loaded from .env.development file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir)

            # Create .env.development with specific values
            env_dev = base_dir / ".env.development"
            env_dev.write_text(
                "DEBUG=false\n"
                "SECRET_KEY=test-secret-from-file\n"
                "ALLOWED_HOSTS=example.com,api.example.com\n"
                "SEND_EMAILS=true\n"
            )

            # Clear cache and load settings
            load_settings.cache_clear()
            settings = load_settings(base_dir)

            # Verify settings were loaded from file
            self.assertFalse(settings.debug)
            self.assertEqual(settings.secret_key, "test-secret-from-file")
            self.assertEqual(settings.allowed_hosts, ["example.com", "api.example.com"])
            self.assertTrue(settings.send_emails)

    def test_load_settings_env_development_overrides_env(self):
        """Test that .env.development values override .env values."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir)

            # Create .env with one set of values
            env_file = base_dir / ".env"
            env_file.write_text("DEBUG=true\nSECRET_KEY=env-secret\n")

            # Create .env.development with different values
            env_dev = base_dir / ".env.development"
            env_dev.write_text("DEBUG=false\nSECRET_KEY=dev-secret\n")

            # Clear cache and load settings
            load_settings.cache_clear()
            settings = load_settings(base_dir)

            # .env.development should win
            self.assertFalse(settings.debug)
            self.assertEqual(settings.secret_key, "dev-secret")

    def test_load_settings_environment_variables_override_files(self):
        """Test that environment variables override file-based settings."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir)

            # Create .env.development
            env_dev = base_dir / ".env.development"
            env_dev.write_text(
                "DEBUG=true\nSECRET_KEY=file-secret\nALLOWED_HOSTS=file.example.com\n"
            )

            # Set environment variables to override
            with mock.patch.dict(
                os.environ,
                {
                    "DEBUG": "false",
                    "SECRET_KEY": "env-var-secret",
                },
            ):
                # Clear cache and load settings
                load_settings.cache_clear()
                settings = load_settings(base_dir)

                # Environment variables should override file
                self.assertFalse(settings.debug)
                self.assertEqual(settings.secret_key, "env-var-secret")

    def test_load_settings_without_env_files_uses_defaults(self):
        """Test that default values are used when no .env files exist."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir)

            # Don't create any .env files
            load_settings.cache_clear()
            settings = load_settings(base_dir)

            # Should use defaults
            self.assertTrue(settings.debug)  # Default is True
            self.assertIsNone(settings.secret_key)
            self.assertEqual(settings.allowed_hosts, ["127.0.0.1", "localhost"])

    def test_load_settings_caching_behavior(self):
        """Test that load_settings uses lru_cache correctly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir)

            # Create .env.development
            env_dev = base_dir / ".env.development"
            env_dev.write_text("DEBUG=false\nSECRET_KEY=cached-secret\n")

            # Clear cache and load settings first time
            load_settings.cache_clear()
            settings1 = load_settings(base_dir)

            # Modify the file
            env_dev.write_text("DEBUG=true\nSECRET_KEY=modified-secret\n")

            # Load settings again - should return cached value
            settings2 = load_settings(base_dir)

            # Should be the same object (cached)
            self.assertIs(settings1, settings2)
            self.assertEqual(settings2.secret_key, "cached-secret")

            # Clear cache and reload - should get new values
            load_settings.cache_clear()
            settings3 = load_settings(base_dir)

            self.assertIsNot(settings1, settings3)
            self.assertEqual(settings3.secret_key, "modified-secret")

    def test_logging_configuration_from_environment(self):
        """Test that logging-related environment variables are parsed correctly."""

        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir)
            env_dev = base_dir / ".env.development"
            env_dev.write_text("DEBUG=true\n")

            with mock.patch.dict(
                os.environ,
                {
                    "LOG_LEVEL": "debug",
                    "LOG_FORMAT": "json",
                    "LOG_TO_CONSOLE": "false",
                    "LOG_TO_FILE": "true",
                    "LOG_REQUEST_ID_HEADER": "X-Trace-ID",
                },
            ):
                load_settings.cache_clear()
                settings = load_settings(base_dir)

            self.assertEqual(settings.resolved_log_level(), "DEBUG")
            self.assertEqual(settings.resolved_log_format(), "json")
            outputs = settings.logging_outputs()
            self.assertIs(outputs["console"], False)
            self.assertIs(outputs["file"], True)
            self.assertEqual(settings.request_id_header(), "X-Trace-ID")


class PydanticValidationTests(TestCase):
    """Test pydantic validation behavior for settings."""

    def test_csv_parsing_for_allowed_hosts(self):
        """Test that comma-separated values are correctly parsed."""
        settings = ProjectSettings(allowed_hosts="host1.com, host2.com,  host3.com")

        self.assertEqual(settings.allowed_hosts, ["host1.com", "host2.com", "host3.com"])

    def test_csv_parsing_for_no_auth_paths(self):
        """Test that comma-separated paths are correctly parsed."""
        settings = ProjectSettings(no_auth_paths="/login, /signup,  /public")

        self.assertEqual(settings.no_auth_paths, ["/login", "/signup", "/public"])

    def test_empty_csv_values_are_filtered(self):
        """Test that empty values in CSV strings are filtered out."""
        settings = ProjectSettings(allowed_hosts="host1.com,,host2.com,")

        self.assertEqual(settings.allowed_hosts, ["host1.com", "host2.com"])

    def test_samesite_cookie_validation_accepts_valid_values(self):
        """Test that valid SameSite cookie values are accepted."""
        # Test each valid value
        for value in ["Lax", "Strict", "None"]:
            settings = ProjectSettings(session_cookie_samesite=value)
            self.assertEqual(settings.session_cookie_samesite, value)

        # Test case insensitivity
        settings = ProjectSettings(session_cookie_samesite="lax")
        self.assertEqual(settings.session_cookie_samesite, "Lax")

    def test_samesite_cookie_validation_rejects_invalid_values(self):
        """Test that invalid SameSite cookie values are rejected."""
        from pydantic import ValidationError

        with self.assertRaises(ValidationError) as cm:
            ProjectSettings(session_cookie_samesite="Invalid")

        self.assertIn("Cookie SameSite", str(cm.exception))

    def test_no_auth_paths_normalized_with_leading_slash(self):
        """Test that no_auth_paths are normalized to have leading slashes."""
        settings = ProjectSettings(no_auth_paths="login,/signup,public")

        resolved = settings.no_auth_paths_resolved

        # All paths should have leading slash
        self.assertEqual(resolved, ["/login", "/signup", "/public"])


class EnvironmentSpecificSettingsTests(TestCase):
    """Test settings behavior across different environments."""

    def test_debug_mode_defaults(self):
        """Test debug mode default behavior."""
        settings = ProjectSettings(debug=True)

        # Debug mode should affect several settings
        self.assertTrue(settings.use_debug_toolbar())
        self.assertFalse(settings.resolved_session_cookie_secure())
        self.assertFalse(settings.resolved_csrf_cookie_secure())

    def test_production_mode_defaults(self):
        """Test production mode default behavior."""
        settings = ProjectSettings(debug=False)

        # Production mode should secure cookies by default
        self.assertFalse(settings.use_debug_toolbar())
        self.assertTrue(settings.resolved_session_cookie_secure())
        self.assertTrue(settings.resolved_csrf_cookie_secure())

    def test_explicit_cookie_security_overrides_debug(self):
        """Test that explicit cookie security settings override debug defaults."""
        settings = ProjectSettings(debug=True, session_cookie_secure=True, csrf_cookie_secure=True)

        # Explicit values should override debug mode
        self.assertTrue(settings.resolved_session_cookie_secure())
        self.assertTrue(settings.resolved_csrf_cookie_secure())

    def test_debug_toolbar_explicit_override(self):
        """Test that explicit debug toolbar setting overrides debug mode."""
        # Debug toolbar disabled even in debug mode
        settings = ProjectSettings(debug=True, enable_debug_toolbar=False)
        self.assertFalse(settings.use_debug_toolbar())

        # Debug toolbar enabled even in production
        settings = ProjectSettings(debug=False, enable_debug_toolbar=True)
        self.assertTrue(settings.use_debug_toolbar())

    def test_secret_key_resolution_in_test_mode(self):
        """Test secret key resolution when running tests."""
        settings = ProjectSettings()

        key = settings.resolved_secret_key(running_tests=True)
        self.assertEqual(key, "test-secret-key")

    def test_secret_key_resolution_in_debug_mode(self):
        """Test secret key resolution in debug mode without explicit key."""
        settings = ProjectSettings(debug=True)

        key = settings.resolved_secret_key(running_tests=False)
        self.assertEqual(key, "development-secret-key")

    def test_secret_key_resolution_requires_value_in_production(self):
        """Test that secret key is required in production mode."""
        settings = ProjectSettings(debug=False)

        with self.assertRaises(ImproperlyConfigured):
            settings.resolved_secret_key(running_tests=False)

    def test_secret_key_resolution_uses_explicit_value(self):
        """Test that explicit secret key is used when provided."""
        settings = ProjectSettings(debug=False, secret_key="explicit-secret-key")

        key = settings.resolved_secret_key(running_tests=False)
        self.assertEqual(key, "explicit-secret-key")

    def test_email_settings_in_debug_mode(self):
        """Test email configuration in debug mode."""
        settings = ProjectSettings(debug=True, send_emails=True)

        email_config = settings.email_settings()

        # Should use console backend in debug mode
        self.assertEqual(email_config.backend, "django.core.mail.backends.console.EmailBackend")

    def test_email_settings_when_send_emails_false(self):
        """Test email configuration when send_emails is disabled."""
        settings = ProjectSettings(debug=False, send_emails=False)

        email_config = settings.email_settings()

        # Should still use console backend
        self.assertEqual(email_config.backend, "django.core.mail.backends.console.EmailBackend")

    def test_email_settings_in_production_with_smtp(self):
        """Test email configuration in production mode with SMTP."""
        settings = ProjectSettings(
            debug=False,
            send_emails=True,
            email_backend="django.core.mail.backends.smtp.EmailBackend",
            email_host="smtp.example.com",
            email_port=587,
            email_use_tls=True,
            email_host_user="user@example.com",
            email_host_password="password123",
            default_from_email="noreply@example.com",
        )

        email_config = settings.email_settings()
        django_kwargs = email_config.as_django_kwargs()

        # Should use SMTP backend with all settings
        self.assertEqual(
            django_kwargs["EMAIL_BACKEND"], "django.core.mail.backends.smtp.EmailBackend"
        )
        self.assertEqual(django_kwargs["EMAIL_HOST"], "smtp.example.com")
        self.assertEqual(django_kwargs["EMAIL_PORT"], 587)
        self.assertTrue(django_kwargs["EMAIL_USE_TLS"])
        self.assertEqual(django_kwargs["EMAIL_HOST_USER"], "user@example.com")
        self.assertEqual(django_kwargs["EMAIL_HOST_PASSWORD"], "password123")
        self.assertEqual(django_kwargs["DEFAULT_FROM_EMAIL"], "noreply@example.com")


class CacheSettingsTests(TestCase):
    """Test cache configuration behavior."""

    def test_cache_settings_defaults_to_locmem_without_redis(self):
        """Test that local memory cache is used when Redis is not configured."""
        settings = ProjectSettings()

        cache_config = settings.cache_settings()

        self.assertEqual(
            cache_config["default"]["BACKEND"], "django.core.cache.backends.locmem.LocMemCache"
        )

    def test_cache_settings_uses_redis_when_configured(self):
        """Test that Redis cache is used when configured."""
        settings = ProjectSettings(redis_url="redis://localhost:6379/1")

        cache_config = settings.cache_settings()

        self.assertEqual(cache_config["default"]["BACKEND"], "django_redis.cache.RedisCache")
        self.assertEqual(cache_config["default"]["LOCATION"], "redis://localhost:6379/1")

    def test_cache_settings_prefers_cache_url_over_redis_url(self):
        """Test that CACHE_URL is preferred over REDIS_URL."""
        settings = ProjectSettings(
            cache_url="redis://cache.example.com:6379/0",
            redis_url="redis://redis.example.com:6379/0",
        )

        cache_config = settings.cache_settings()

        self.assertEqual(cache_config["default"]["LOCATION"], "redis://cache.example.com:6379/0")


class LogSettingsTests(TestCase):
    """Test log file path configuration."""

    def test_log_file_path_defaults_to_base_dir(self):
        """Test that log file defaults to base_dir/debug.log."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir)
            settings = ProjectSettings()

            log_path = settings.log_file_path(base_dir)

            self.assertEqual(log_path, base_dir / "debug.log")

    def test_log_file_path_uses_custom_directory(self):
        """Test that custom log directory is used when specified."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir)
            log_dir = Path(tmpdir) / "logs"

            settings = ProjectSettings(log_directory=str(log_dir))

            log_path = settings.log_file_path(base_dir)

            # Should use custom directory
            self.assertEqual(log_path, log_dir / "debug.log")
            # Directory should be created
            self.assertTrue(log_dir.exists())

    def test_log_file_path_creates_directory_if_not_exists(self):
        """Test that log directory is created if it doesn't exist."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir)
            log_dir = Path(tmpdir) / "custom" / "logs"

            settings = ProjectSettings(log_directory=str(log_dir))

            # Directory should not exist yet
            self.assertFalse(log_dir.exists())

            log_path = settings.log_file_path(base_dir)

            # Directory should now exist
            self.assertTrue(log_dir.exists())
            self.assertEqual(log_path, log_dir / "debug.log")


class CelerySettingsTests(TestCase):
    """Test Celery configuration behavior."""

    def test_celery_broker_uses_default_when_not_configured(self):
        """Test default Celery broker URL."""
        settings = ProjectSettings()

        broker_url = settings.resolved_celery_broker()

        self.assertEqual(broker_url, "redis://localhost:6379/0")

    def test_celery_backend_uses_default_when_not_configured(self):
        """Test default Celery result backend URL."""
        settings = ProjectSettings()

        backend_url = settings.resolved_celery_backend()

        self.assertEqual(backend_url, "redis://localhost:6379/0")

    def test_celery_broker_uses_explicit_url(self):
        """Test that explicit Celery broker URL is used."""
        settings = ProjectSettings(celery_broker_url="redis://broker.example.com:6379/0")

        broker_url = settings.resolved_celery_broker()

        self.assertEqual(broker_url, "redis://broker.example.com:6379/0")

    def test_celery_backend_uses_explicit_url(self):
        """Test that explicit Celery result backend URL is used."""
        settings = ProjectSettings(celery_result_backend="redis://backend.example.com:6379/0")

        backend_url = settings.resolved_celery_backend()

        self.assertEqual(backend_url, "redis://backend.example.com:6379/0")

    def test_celery_falls_back_to_redis_url(self):
        """Test that Celery uses REDIS_URL as fallback."""
        settings = ProjectSettings(redis_url="redis://shared.example.com:6379/0")

        broker_url = settings.resolved_celery_broker()
        backend_url = settings.resolved_celery_backend()

        self.assertEqual(broker_url, "redis://shared.example.com:6379/0")
        self.assertEqual(backend_url, "redis://shared.example.com:6379/0")

    def test_celery_specific_urls_override_redis_url(self):
        """Test that Celery-specific URLs override REDIS_URL."""
        settings = ProjectSettings(
            redis_url="redis://shared.example.com:6379/0",
            celery_broker_url="redis://broker.example.com:6379/0",
            celery_result_backend="redis://backend.example.com:6379/0",
        )

        broker_url = settings.resolved_celery_broker()
        backend_url = settings.resolved_celery_backend()

        self.assertEqual(broker_url, "redis://broker.example.com:6379/0")
        self.assertEqual(backend_url, "redis://backend.example.com:6379/0")
