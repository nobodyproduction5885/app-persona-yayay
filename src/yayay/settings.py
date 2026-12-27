from __future__ import annotations

from collections.abc import Sequence
import os
from pathlib import Path
import sys

from core.configuration import load_settings, project_settings_json_schema
from core.extensions.registry import bootstrap_extensions
from core.observability import init_event_emitter, init_metrics, init_tracing
from core.observability.logging import build_logging_config

SRC_DIR = Path(__file__).resolve().parent.parent
BASE_DIR = SRC_DIR.parent
settings_profile = load_settings(BASE_DIR)
SETTINGS_JSON_SCHEMA = project_settings_json_schema()


def _is_running_tests(argv: Sequence[str]) -> bool:
    """Return ``True`` when the current process appears to be executing tests."""

    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("PYTEST_RUNNING") == "1":
        return True
    return any(
        arg == "test"
        or arg.endswith("pytest")
        or arg.endswith("py.test")
        or "pytest" in arg
        or "py.test" in arg
        for arg in argv
    )


RUNNING_TESTS = _is_running_tests(sys.argv)
ENABLE_DEBUG_TOOLBAR = settings_profile.use_debug_toolbar() and not RUNNING_TESTS

SECRET_KEY = settings_profile.resolved_secret_key(running_tests=RUNNING_TESTS)
DEBUG = settings_profile.debug

ALLOWED_HOSTS = settings_profile.allowed_hosts_resolved
if RUNNING_TESTS and "testserver" not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append("testserver")

SEND_EMAILS = settings_profile.send_emails
PROJECT_SETTINGS_PROFILE = settings_profile
LOG_FILE_PATH = settings_profile.log_file_path(BASE_DIR)
METRICS_STATE = init_metrics(settings_profile.metrics_config(BASE_DIR))
TRACING_STATE = init_tracing(settings_profile.tracing_config())
EVENT_EMITTER = init_event_emitter(METRICS_STATE, TRACING_STATE)
METRICS_EXPORT_PATH = METRICS_STATE.config.endpoint_path
METRICS_EXPORT_ENABLED = METRICS_STATE.enabled and METRICS_STATE.config.endpoint_enabled
METRICS_EXPORT_AUTH_TOKEN = METRICS_STATE.config.endpoint_auth_token
TRACING_ENABLED = TRACING_STATE.enabled
REGISTERED_EXTENSIONS = bootstrap_extensions(
    settings_profile, METRICS_STATE, TRACING_STATE, EVENT_EMITTER
)
REQUEST_ID_HEADER = settings_profile.request_id_header()
COLLECTIVES_AUDIT_MAX_AGE_MINUTES = settings_profile.collectives_audit_max_age_minutes
COLLECTIVES_EXTENSION_IMPORTS = settings_profile.collectives_extension_import_paths()
GOOGLE_MAPS_API_KEY = settings_profile.google_maps_api_key or ""

# Application definition
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.sites",  # Required for allauth
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    # Third-party apps
    "guardian",
    "rest_framework",
    "rest_framework.authtoken",
    "dj_rest_auth",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "dj_rest_auth.registration",
    # Your apps
    "core",
    "home",
    "artifacts",
    "users",
    "collectives",
    "goals",
    "problems",
    "prompts",
    "possessions",
    "personas",
    "solutions",
    "social",
    "metrics",
    "content",
    "leveling",
    "transactions",
]

if ENABLE_DEBUG_TOOLBAR:
    INSTALLED_APPS.append("debug_toolbar")

# Celery Configuration
CELERY_BROKER_URL = settings_profile.resolved_celery_broker()
CELERY_RESULT_BACKEND = settings_profile.resolved_celery_backend()
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "UTC"

# Cache Configuration
CACHES = settings_profile.cache_settings()

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
    "guardian.backends.ObjectPermissionBackend",
]

SITE_ID = 1

ACCOUNT_LOGIN_METHODS = {"username"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "username*", "password1*", "password2*"]
ACCOUNT_EMAIL_VERIFICATION = "mandatory"

LOGIN_REDIRECT_URL = "home"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
]

if ENABLE_DEBUG_TOOLBAR:
    MIDDLEWARE.append("debug_toolbar.middleware.DebugToolbarMiddleware")

if ENABLE_DEBUG_TOOLBAR:
    INTERNAL_IPS = ["127.0.0.1", "localhost"]

ROOT_URLCONF = "yayay.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [SRC_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.google_maps_api_key",
            ],
        },
    }
]

WSGI_APPLICATION = "yayay.wsgi.application"

DATABASES = settings_profile.database_config(BASE_DIR)

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_L10N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [SRC_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

HANDLER404 = "core.views.error_404"
HANDLER500 = "core.views.error_500"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

SECURE_BROWSER_XSS_FILTER = True
X_FRAME_OPTIONS = "SAMEORIGIN"
SECURE_CONTENT_TYPE_NOSNIFF = True

LOGGING = build_logging_config(settings_profile, LOG_FILE_PATH)

AUTH_USER_MODEL = "users.User"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework.authentication.SessionAuthentication",
        "rest_framework.authentication.TokenAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 10,
    "DEFAULT_THROTTLE_CLASSES": (
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ),
    "DEFAULT_THROTTLE_RATES": {
        "anon": "100/day",
        "user": "1000/day",
    },
}

NO_AUTH_PATHS = settings_profile.no_auth_paths_resolved

EMAIL_SETTINGS = settings_profile.email_settings().as_django_kwargs()
globals().update(EMAIL_SETTINGS)

# Debug Toolbar settings
DEBUG_TOOLBAR_CONFIG = {
    "SHOW_TOOLBAR_CALLBACK": lambda request: settings_profile.use_debug_toolbar(),
    "DISABLE_PANELS": {
        "debug_toolbar.panels.profiling.ProfilingPanel",
    },
}

SESSION_COOKIE_SECURE = settings_profile.resolved_session_cookie_secure()
SESSION_COOKIE_SAMESITE = settings_profile.session_cookie_samesite
CSRF_COOKIE_SECURE = settings_profile.resolved_csrf_cookie_secure()
CSRF_COOKIE_SAMESITE = settings_profile.csrf_cookie_samesite
