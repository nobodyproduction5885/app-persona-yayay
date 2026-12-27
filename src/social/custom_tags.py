import operator
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from math import isnan
from numbers import Number
from typing import Any

from django import template
from django.utils import timezone

register = template.Library()


@register.simple_tag
def button_label(action, user_role=None):
    labels = {
        "submit": "Submit",
        "delete": "Delete",
        "confirm": "Confirm",
    }
    special_labels = {
        ("delete", "admin"): "Permanently Delete",
    }
    return special_labels.get((action, user_role), labels.get(action, "Click"))


@register.filter
def format_date(value, format_string="%Y-%m-%d %H:%M"):
    return timezone.localtime(value).strftime(format_string)


@register.simple_tag(takes_context=True)
def display_for_role(context, role_required):
    user = context["request"].user
    return user.is_authenticated and getattr(user, "role", None) == role_required


_MISSING = object()


@dataclass(slots=True)
class _SummaryAccumulator:
    """Mutable helper that tracks the running summary for ``summarize_data``."""

    count: int = 0
    max_value: Any = None
    _has_value: bool = False

    def observe(self, item: Any) -> None:
        """Update the summary using ``item`` while tolerating invalid values."""

        self.count += 1

        has_item_value, value = _extract_value(item)
        if not has_item_value or _should_skip_value(value):
            return

        if not self._has_value:
            if not _is_comparable(value):
                return
            self.max_value = value
            self._has_value = True
            return

        if _is_greater(value, self.max_value):
            self.max_value = value

    def as_summary(self) -> dict[str, Any]:
        return {"count": self.count, "max_value": self.max_value if self._has_value else None}


# Cache whether specific value types can be compared reliably to avoid
# re-running expensive capability checks for every observation.
_COMPARABLE_CACHE: dict[type[Any], bool] = {}


def _as_iterable(data: Iterable[Any] | Any) -> Iterator[Any]:
    """Return an iterator over *data* treating atomic values as a single item."""

    if data is None:
        return iter(())
    if isinstance(data, str | bytes):
        return iter((data,))
    if isinstance(data, Mapping):
        if "value" in data:
            return iter((data,))
        return iter(data.values())
    if isinstance(data, Iterable):
        return iter(data)
    return iter((data,))


def _extract_value(item: Any) -> tuple[bool, Any]:
    """Safely extract a ``value`` field from mappings or objects.

    Returns a tuple ``(has_value, value)`` so callers can distinguish between
    items where no value is present and those where the extracted value should
    be considered part of the summary.
    """

    if isinstance(item, Mapping):
        # Mapping-like objects expose the ``value`` key directly.
        if "value" in item:
            value = item["value"]
            return (True, value) if _is_supported_scalar(value) else (False, _MISSING)
        return False, _MISSING

    try:
        extracted = operator.attrgetter("value")(item)
    except AttributeError:
        extracted = _MISSING
    except Exception:
        return False, _MISSING
    else:
        return (True, extracted) if _is_supported_scalar(extracted) else (False, _MISSING)

    # Bare primitives are treated as the value themselves.
    return (True, item) if _is_supported_scalar(item) else (False, _MISSING)


def _should_skip_value(value: Any) -> bool:
    """Return ``True`` when *value* should be ignored in the summary."""

    if value is None:
        return True
    if isinstance(value, float) and isnan(value):
        return True
    if isinstance(value, Number) and hasattr(value, "is_nan"):
        try:
            return bool(value.is_nan())
        except TypeError:
            return False
    return False


def _is_supported_scalar(value: Any) -> bool:
    """Return ``True`` for scalar values that can be ordered reliably."""

    if isinstance(value, bool):
        return True
    if isinstance(value, str | bytes | bytearray | memoryview):
        return True
    if isinstance(value, Number):
        return not isinstance(value, complex)
    if isinstance(value, datetime | date | time | timedelta):
        return True
    if isinstance(value, Iterable):
        return False
    return hasattr(value, "__lt__") and hasattr(value, "__gt__")


def _is_comparable(value: Any) -> bool:
    """Return True when *value* supports ordering comparisons."""

    value_type = type(value)
    cached = _COMPARABLE_CACHE.get(value_type)
    if cached is not None:
        return cached

    try:
        operator.lt(value, value)
        operator.gt(value, value)
    except TypeError:
        result = False
    except Exception:
        result = True
    else:
        result = True

    _COMPARABLE_CACHE[value_type] = result
    return result


def _is_greater(candidate: Any, current: Any) -> bool:
    """Return ``True`` when *candidate* is greater than *current* without raising."""

    try:
        return candidate > current
    except TypeError:
        return False
    except Exception:
        return False


@register.simple_tag
def summarize_data(data: Iterable[Any] | None) -> dict[str, Any]:
    """Return a summary with total item count and maximum ``value``.

    The helper accepts any iterable including generators. Items lacking a
    ``value`` attribute or key are ignored, while bare primitives are treated as
    their own values when they are scalars (numbers, strings, datetimes). ``None``
    or NaN values are skipped. When incomparable values are encountered we
    continue processing the remaining items instead of aborting the summary.
    """

    if data is None:
        return {"count": 0, "max_value": None}

    iterable = _as_iterable(data)

    accumulator = _SummaryAccumulator()

    for item in iterable:
        accumulator.observe(item)

    return accumulator.as_summary()


@register.simple_tag
def embed_twitter_post(post_id):
    return (
        '<blockquote class="twitter-tweet">'
        f'<a href="https://twitter.com/user/status/{post_id}"></a>'
        "</blockquote>"
        '<script async src="https://platform.twitter.com/widgets.js" charset="utf-8"></script>'
    )


@register.simple_tag
def css_class_for_status(status):
    return {
        "new": "bg-success",
        "pending": "bg-warning",
        "closed": "bg-secondary",
    }.get(status, "bg-primary")


@register.filter
def replace_value(value, arg):
    return value.replace("_", " ").capitalize()
