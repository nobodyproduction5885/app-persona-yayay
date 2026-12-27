"""Helpers for retrieving treasury-managed configuration values."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Protocol

from django.conf import settings


DecimalInput = Decimal | int | float | str


class CashOutLimitProvider(Protocol):
    """Protocol describing callables that resolve a cash-out limit."""

    def __call__(self) -> DecimalInput:
        """Return the current cash-out limit as a numeric value."""


@dataclass(frozen=True)
class TreasuryLimits:
    """Container for treasury-managed monetary configuration values."""

    cash_out_limit: Decimal


_DEFAULT_CASH_OUT_LIMIT = Decimal("100.00")


def _coerce_decimal(value: DecimalInput) -> Decimal:
    """Return a ``Decimal`` representation of ``value`` with cents precision."""

    try:
        coerced = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return _DEFAULT_CASH_OUT_LIMIT

    if coerced <= 0:
        return _DEFAULT_CASH_OUT_LIMIT

    return coerced.quantize(Decimal("0.01"))


def _resolve_cash_out_limit() -> Decimal:
    """Resolve the treasury cash-out limit from Django settings."""

    configured = getattr(settings, "TREASURY_CASH_OUT_LIMIT", _DEFAULT_CASH_OUT_LIMIT)

    if isinstance(configured, (int, float, str, Decimal)):
        return _coerce_decimal(configured)

    if isinstance(configured, TreasuryLimits):
        return configured.cash_out_limit

    if callable(configured):
        provider: CashOutLimitProvider = configured  # type: ignore[assignment]
        return _coerce_decimal(provider())

    return _DEFAULT_CASH_OUT_LIMIT


def get_treasury_limits() -> TreasuryLimits:
    """Return the active treasury configuration with sane fallbacks."""

    return TreasuryLimits(cash_out_limit=_resolve_cash_out_limit())


def get_cash_out_limit() -> Decimal:
    """Return the treasury-defined monthly cash-out limit."""

    return get_treasury_limits().cash_out_limit

