"""Source-level guard for deferred theme-only map and chart assets.

These tests do not claim browser/runtime acceptance. They prevent shared layout
imports from silently reintroducing optional vendor requests and console noise.
"""

from pathlib import Path


SRC_ROOT = Path(__file__).resolve().parents[2]
SHARED_TEMPLATES = (
    SRC_ROOT / "templates" / "snippets" / "_scripts.html",
    SRC_ROOT / "templates" / "includes" / "_scripts.html",
)

OPTIONAL_HELPERS = ("google-maps.js", "chart-morris-custom.js")
OPTIONAL_CDNS = ("morris.js/", "raphael/", "gmaps.js/", "maps.googleapis.com/")


def test_shared_scripts_do_not_load_optional_map_chart_theme_demos():
    for template in SHARED_TEMPLATES:
        source = template.read_text(encoding="utf-8")
        for helper in OPTIONAL_HELPERS:
            assert f"js/common/{helper}" not in source, (template, helper)
        for vendor in OPTIONAL_CDNS:
            assert vendor not in source, (template, vendor)


def test_dormant_optional_helpers_do_not_error_when_vendors_are_missing():
    maps = (SRC_ROOT / "static" / "js" / "common" / "google-maps.js").read_text(
        encoding="utf-8"
    )
    charts = (
        SRC_ROOT / "static" / "js" / "common" / "chart-morris-custom.js"
    ).read_text(encoding="utf-8")

    assert "typeof GMaps !== 'undefined'" in maps
    assert "typeof Morris !== 'undefined'" in charts
    assert "console.error('GMaps is not defined.')" not in maps
    assert "console.error('Morris.js is not defined.')" not in charts
