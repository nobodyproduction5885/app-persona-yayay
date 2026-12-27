from __future__ import annotations

from pathlib import Path

from scripts import scaffold


def test_scaffold_extension_creates_module(tmp_path: Path) -> None:
    target = tmp_path / "extensions"
    exit_code = scaffold.main(
        [
            "extension",
            "demo.analytics",
            "--directory",
            str(target),
        ]
    )

    assert exit_code == 0
    output = target / "demo" / "analytics.py"
    assert output.exists()
    contents = output.read_text(encoding="utf-8")
    assert "class AnalyticsExtension(BaseExtension)" in contents
    assert "extension.demo.analytics.bootstrap" in contents
    assert "TODO(P3, 2d):" in contents


def test_scaffold_extension_respects_force(tmp_path: Path) -> None:
    target = tmp_path / "extensions"
    output = target / "demo" / "analytics.py"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("sentinel", encoding="utf-8")

    fail_code = scaffold.main(
        [
            "extension",
            "demo.analytics",
            "--directory",
            str(target),
        ]
    )
    assert fail_code == 1
    assert output.read_text(encoding="utf-8") == "sentinel"

    success_code = scaffold.main(
        [
            "extension",
            "demo.analytics",
            "--directory",
            str(target),
            "--force",
            "--key",
            "demo.analytics",  # explicit to ensure override still succeeds
        ]
    )
    assert success_code == 0
    assert "sentinel" not in output.read_text(encoding="utf-8")


def test_scaffold_extension_package_creates_structure(tmp_path: Path) -> None:
    target = tmp_path / "extensions"
    exit_code = scaffold.main(
        [
            "extension-package",
            "demo.analytics",
            "--directory",
            str(target),
        ]
    )

    assert exit_code == 0
    package_root = target / "demo" / "analytics"
    assert (package_root / "extension.py").exists()
    assert (package_root / "__init__.py").exists()
    assert (package_root / "README.md").exists()
    tests = list((package_root / "tests").glob("test_*_extension.py"))
    assert tests, "Test scaffold should be generated"
    extension_source = (package_root / "extension.py").read_text(encoding="utf-8")
    assert "class AnalyticsExtension" in extension_source


def test_scaffold_persona_extension_creates_module(tmp_path: Path) -> None:
    target = tmp_path / "personas" / "extensions"
    exit_code = scaffold.main(
        [
            "persona-extension",
            "demo.preferences",
            "--directory",
            str(target),
        ]
    )

    assert exit_code == 0
    module_path = target / "demo" / "preferences.py"
    assert module_path.exists()
    contents = module_path.read_text(encoding="utf-8")
    assert "class PreferencesExtension(PersonaPreferenceExtension)" in contents
    assert "PronounChoice" in contents
    assert "TimezoneChoice" in contents
