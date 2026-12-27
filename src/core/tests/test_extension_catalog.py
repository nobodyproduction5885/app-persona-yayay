import json
from io import StringIO

from django.core.management import call_command
from django.test.utils import override_settings

from core.configuration import ProjectSettings
from core.extensions.catalog import build_catalog


def test_build_catalog_lists_declared_extensions() -> None:
    settings = ProjectSettings(
        extensions=["core.extensions.sample.SampleTelemetryExtension"],
        extensions_autodiscover=False,
    )

    catalog = build_catalog(settings)

    assert [manifest.import_path for manifest in catalog.declared] == [
        "core.extensions.sample.SampleTelemetryExtension"
    ]
    assert [manifest.import_path for manifest in catalog.effective] == [
        "core.extensions.sample.SampleTelemetryExtension"
    ]
    assert catalog.suppressed == ()
    assert catalog.unused_disable_tokens == ()


def test_build_catalog_marks_disabled_extensions() -> None:
    settings = ProjectSettings(
        extensions=["core.extensions.sample.SampleTelemetryExtension"],
        extensions_disable=["core.extensions.sample.sampletelemetryextension"],
        extensions_autodiscover=False,
    )

    catalog = build_catalog(settings)

    assert catalog.effective == ()
    assert catalog.suppressed
    assert catalog.suppressed[0].identifier == "core.extensions.sample.SampleTelemetryExtension"
    assert "import path token" in catalog.suppressed[0].reason
    assert catalog.unused_disable_tokens == ()


@override_settings(
    settings_profile=ProjectSettings(
        extensions=["core.extensions.sample.SampleTelemetryExtension"],
        extensions_autodiscover=False,
    )
)
def test_extension_catalog_command_outputs_json() -> None:
    buffer = StringIO()
    call_command("extension_catalog", format="json", stdout=buffer)
    payload = json.loads(buffer.getvalue())

    assert payload["declared"][0]["import_path"] == "core.extensions.sample.SampleTelemetryExtension"
    assert payload["effective"][0]["import_path"] == "core.extensions.sample.SampleTelemetryExtension"

