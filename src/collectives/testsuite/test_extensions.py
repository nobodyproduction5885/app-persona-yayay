"""Tests for the collectives extension registry and commands."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import override_settings

from collectives.extensions import (
    bootstrap_collective_extensions,
    build_collective_catalog,
    clear_collective_extension_registry,
)
from collectives.extensions.plugins.audit_latency import CollectiveAuditLatencyExtension
from collectives.models import Collective, CollectiveMembership, CollectiveMembershipAudit
from core.configuration import ProjectSettings
from core.observability import init_event_emitter, init_metrics, init_tracing

User = get_user_model()


pytestmark = pytest.mark.django_db

_REFERENCE_EXTENSION = (
    "collectives.extensions.plugins.audit_latency.CollectiveAuditLatencyExtension"
)


@pytest.fixture(autouse=True)
def reset_collectives_registry() -> None:
    clear_collective_extension_registry()
    yield
    clear_collective_extension_registry()


def _collectives_profile(*, enabled: bool) -> ProjectSettings:
    """Build an explicit profile without consulting repository dotenv files."""

    return ProjectSettings(
        _env_file=None,
        metrics_enabled=enabled,
        metrics_endpoint_enabled=False,
        metrics_include_runtime_metrics=False,
        tracing_enabled=False,
        tracing_instrument_django=False,
        collectives_extensions=[_REFERENCE_EXTENSION] if enabled else [],
        collectives_extensions_disable=[],
        collectives_extensions_autodiscover=False,
    )


def _bootstrap_handles(profile: ProjectSettings | None = None):
    base_dir = Path(getattr(settings, "BASE_DIR", Path.cwd()))
    profile = profile or _collectives_profile(enabled=True)
    metrics_state = init_metrics(profile.metrics_config(base_dir))
    tracing_state = init_tracing(profile.tracing_config())
    events = init_event_emitter(metrics_state, tracing_state)
    handles = bootstrap_collective_extensions(profile, metrics_state, tracing_state, events)
    return profile, handles


def test_minimal_profile_keeps_collective_extensions_disabled() -> None:
    profile, handles = _bootstrap_handles(_collectives_profile(enabled=False))
    catalog = build_collective_catalog(profile, handles=handles)

    assert handles == ()
    assert catalog.loaded == ()
    assert catalog.configured == ()


@pytest.mark.django_db
def test_bootstrap_collective_extensions_registers_reference_plugin() -> None:
    _profile, handles = _bootstrap_handles()
    keys = {handle.key for handle in handles}
    assert "collectives.extension.audit_latency" in keys


@pytest.mark.django_db
def test_collective_extension_catalog_includes_loaded_handles() -> None:
    profile, handles = _bootstrap_handles()
    catalog = build_collective_catalog(profile, handles=handles)
    assert any(record.key == "collectives.extension.audit_latency" for record in catalog.loaded)
    assert catalog.disabled == tuple(profile.collectives_extensions_disable)


@pytest.mark.django_db
def test_collective_extension_commands_render_output() -> None:
    profile, handles = _bootstrap_handles()

    buffer = io.StringIO()
    call_command("list_collective_extensions", stdout=buffer)
    output = buffer.getvalue()
    assert "collectives.extension.audit_latency" in output

    with override_settings(settings_profile=profile):
        buffer = io.StringIO()
        call_command("collective_extension_catalog", "--format", "json", stdout=buffer)
    payload = json.loads(buffer.getvalue())
    expected = build_collective_catalog(profile, handles=handles).to_dict()
    expected_json = json.loads(json.dumps(expected))
    assert payload == expected_json


@pytest.mark.django_db
def test_audit_latency_extension_updates_gauge_on_audit_events() -> None:
    _profile, handles = _bootstrap_handles()
    extension = next(
        handle.instance
        for handle in handles
        if isinstance(handle.instance, CollectiveAuditLatencyExtension)
    )
    assert extension._gauge is not None  # type: ignore[attr-defined]

    collective = Collective.objects.create(name="Telemetry", description="Telemetry")
    member = User.objects.create_user("tele_member", "tele@example.com", "password")
    CollectiveMembership.objects.create(collective=collective, user=member, role="member")
    CollectiveMembershipAudit.objects.create(
        collective=collective,
        member=member,
        actor=None,
        action=CollectiveMembershipAudit.ACTION_ADDED,
    )

    extension.refresh_metric()
    gauge = extension._gauge  # type: ignore[attr-defined]
    samples = next(iter(gauge.collect())).samples  # type: ignore[misc]
    assert samples
    value = samples[0].value
    assert value >= 0
