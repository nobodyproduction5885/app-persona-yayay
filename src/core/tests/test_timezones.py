"""Regression coverage for timezone helper utilities."""
from __future__ import annotations

import pytest

from core.timezones import get_timezone_label, is_supported_timezone


@pytest.mark.parametrize("identifier", ["UTC", "Europe/Zurich"])
def test_is_supported_timezone_accepts_known_identifiers(identifier: str) -> None:
    assert is_supported_timezone(identifier) is True


def test_is_supported_timezone_rejects_invalid_identifier() -> None:
    assert is_supported_timezone("Mars/Colony") is False


@pytest.mark.parametrize(
    ("value", "expected_substring"),
    [
        (None, ""),
        ("", ""),
        ("Europe/London", "London"),
        ("Europe/Zurich", "Zurich"),
    ],
)
def test_get_timezone_label_handles_known_and_unknown_values(
    value: str | None, expected_substring: str
) -> None:
    label = get_timezone_label(value)
    assert expected_substring in label
