"""Views for managing token transactions, purchases, and badge economy flows."""

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import transaction as db_transaction
from django.shortcuts import get_object_or_404, redirect, render

from .forms import TokenPurchaseForm, TokenTransactionForm
from .models import TokenTransaction


def _lock_user_for_update(user_id):
    """Return a row-level locked user instance for balance adjustments."""
    user_model = get_user_model()
    return user_model.objects.select_for_update().get(pk=user_id)


@login_required
def transactions_list(request):
    """Render a list of the user's token transactions ordered by recency."""

    transactions = TokenTransaction.objects.filter(user=request.user).order_by("-created_at")
    return render(request, "transactions/transactions_list.html", {"transactions": transactions})


@login_required
def transaction_detail(request, transaction_id):
    """Display details for a specific token transaction owned by the user."""

    transaction = get_object_or_404(TokenTransaction, id=transaction_id, user=request.user)
    return render(request, "transactions/transaction_detail.html", {"transaction": transaction})


@login_required
def transaction_create(request):
    """Allow a user to spend tokens against a purchase request."""

    if request.method == "POST":
        form = TokenTransactionForm(request.POST)
        if form.is_valid():
            with db_transaction.atomic():
                user = _lock_user_for_update(request.user.pk)
                amount = form.cleaned_data["amount"]

                if amount > user.token_balance:
                    form.add_error("amount", "Insufficient token balance.")
                else:
                    transaction = form.save(commit=False)
                    transaction.user = user
                    transaction.transaction_type = "spend"
                    user.token_balance -= amount
                    user.save(update_fields=["token_balance"])
                    transaction.save()
                    messages.success(request, "Transaction successful!")
                    return redirect("transactions:transactions_list")
    else:
        form = TokenTransactionForm()
    return render(request, "transactions/transaction_form.html", {"form": form, "mode": "create"})


@login_required
def purchase_tokens(request):
    """Handle token purchase flows, crediting the user's balance upon success."""

    if request.method == "POST":
        form = TokenPurchaseForm(request.POST)
        if form.is_valid():
            purchase_amount = form.cleaned_data["amount"]
            with db_transaction.atomic():
                user = _lock_user_for_update(request.user.pk)
                TokenTransaction.objects.create(
                    user=user, amount=purchase_amount, transaction_type="purchase"
                )
                user.token_balance += purchase_amount
                user.save(update_fields=["token_balance"])
            messages.success(request, f"Successfully purchased {purchase_amount} tokens!")
            return redirect("transactions:transactions_list")
    else:
        form = TokenPurchaseForm()
    return render(request, "transactions/purchase_tokens.html", {"form": form})


@login_required
def cash_out_tokens(request):
    """Attempt to cash out tokens for the authenticated user."""

    if request.method == "POST":
        from decimal import Decimal

        cash_out_amount = Decimal(request.POST.get("amount", 0))
        if cash_out_amount <= 0:
            messages.error(request, "Invalid cash-out amount.")
            return redirect("transactions:cash_out_tokens")

        try:
            transaction = TokenTransaction(
                user=request.user, amount=-cash_out_amount, transaction_type="cash_out"
            )
            transaction.perform_cash_out(cash_out_amount)
            messages.success(request, f"Successfully cashed out {cash_out_amount} tokens!")
        except ValueError as e:
            messages.error(request, str(e))
        return redirect("transactions:transactions_list")
    else:
        return render(request, "transactions/cash_out_tokens.html")


@login_required
def earn_tokens(request):
    """Render educational content about non-purchase token earning paths."""

    # TODO(P2, 4d): Surface live quests and streak bonuses once the rewards
    # service exposes its public API. (Tracked in TASKLIST.md: TK-20250310-018.)
    return render(request, "transactions/earn_tokens.html")


@login_required
def transaction_update(request, transaction_id):
    """Edit an existing spend transaction while reconciling balances."""

    transaction = get_object_or_404(TokenTransaction, id=transaction_id, user=request.user)
    if transaction.transaction_type != "spend":
        messages.error(request, "You can only update 'spend' transactions.")
        return redirect("transactions:transactions_list")

    if request.method == "POST":
        form = TokenTransactionForm(request.POST, instance=transaction)
        if form.is_valid():
            new_amount = form.cleaned_data["amount"]
            with db_transaction.atomic():
                user = _lock_user_for_update(request.user.pk)
                locked_transaction = TokenTransaction.objects.select_for_update().get(
                    pk=transaction.pk, user=user
                )
                delta = new_amount - locked_transaction.amount

                if delta > 0 and delta > user.token_balance:
                    form.add_error("amount", "Insufficient token balance to increase this spend.")
                else:
                    if delta != 0:
                        user.token_balance -= delta
                        user.save(update_fields=["token_balance"])
                    locked_transaction.amount = new_amount
                    locked_transaction.save(update_fields=["amount"])
                    messages.success(request, "Transaction updated successfully!")
                    return redirect("transactions:transactions_list")
    else:
        form = TokenTransactionForm(instance=transaction)
    return render(request, "transactions/transaction_form.html", {"form": form, "mode": "update"})


@login_required
def transaction_delete(request, transaction_id):
    """Delete a spend transaction and refund the associated token amount."""

    transaction = get_object_or_404(TokenTransaction, id=transaction_id, user=request.user)
    if transaction.transaction_type != "spend":
        messages.error(request, "You can only delete 'spend' transactions.")
        return redirect("transactions:transactions_list")

    if request.method == "POST":
        with db_transaction.atomic():
            user = _lock_user_for_update(request.user.pk)
            locked_transaction = TokenTransaction.objects.select_for_update().get(
                pk=transaction.pk, user=user
            )
            user.token_balance += locked_transaction.amount
            user.save(update_fields=["token_balance"])
            locked_transaction.delete()
        messages.success(request, "Transaction deleted and tokens refunded successfully!")
        return redirect("transactions:transactions_list")
    return render(
        request, "transactions/transaction_confirm_delete.html", {"transaction": transaction}
    )
