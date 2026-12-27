"""Smoke test for the generated extension package."""

from ${module_path} import ${class_name}


def test_extension_metadata():
    extension = ${class_name}()
    assert extension.key == ${key_literal}
    assert extension.name

