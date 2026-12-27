"""Models for tracking token and badge economy events."""

from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from core.models import Badge
from .treasury import get_cash_out_limit


class TokenTransaction(models.Model):
    """Ledger entry tracking a token purchase, spend, or cash-out."""

    TRANSACTION_TYPES = (
        ("purchase", "Purchase"),
        ("spend", "Spend"),
        ("cash_out", "Cash Out"),
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="token_transactions"
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    transaction_type = models.CharField(max_length=10, choices=TRANSACTION_TYPES, default="spend")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        """Return a compact representation used in admin tables."""

        return f"TokenTransaction: {self.amount} by {self.user.username} ({self.transaction_type})"

    def can_cash_out(self):
        """Return whether the user is eligible to cash out based on cooldown rules."""

        last_cash_out = (
            TokenTransaction.objects.filter(user=self.user, transaction_type="cash_out")
            .order_by("-created_at")
            .first()
        )

        if last_cash_out and (timezone.now() - last_cash_out.created_at < timedelta(days=30)):
            return False
        return True

    def perform_cash_out(self, amount):
        """Validate and record a cash-out transaction while updating balances."""

        if not self.can_cash_out():
            raise ValueError("You can only cash out once a month.")

        max_cash_out_amount = get_cash_out_limit()
        cash_out_amount = min(amount, self.user.token_balance, max_cash_out_amount)

        cash_out_amount = Decimal(cash_out_amount).quantize(Decimal("0.01"))

        if cash_out_amount <= 0:
            raise ValueError("Cash-out amount must be positive and not exceed your token balance.")

        self.user.token_balance -= cash_out_amount
        self.user.save()

        TokenTransaction.objects.create(
            user=self.user,
            amount=-cash_out_amount,
            transaction_type="cash_out",
        )


class BadgeTransaction(models.Model):
    """Record that a badge was awarded to a user."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="badge_transactions"
    )
    badge = models.ForeignKey(Badge, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        """Return a readable badge award description."""

        return f"BadgeTransaction: {self.badge.name} to {self.user.username}"


