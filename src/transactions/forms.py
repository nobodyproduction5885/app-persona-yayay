from django import forms

from .models import BadgeTransaction, TokenTransaction


class TokenTransactionForm(forms.ModelForm):
    class Meta:
        model = TokenTransaction
        fields = ["amount"]

    def clean_amount(self):
        amount = self.cleaned_data.get("amount")
        if amount is None or amount <= 0:
            raise forms.ValidationError("Amount must be greater than zero.")
        return amount


class BadgeTransactionForm(forms.ModelForm):
    class Meta:
        model = BadgeTransaction
        fields = ["badge"]


class TokenPurchaseForm(forms.ModelForm):
    class Meta:
        model = TokenTransaction
        fields = ["amount"]

    def clean_amount(self):
        amount = self.cleaned_data.get("amount")
        if amount is None or amount <= 0:
            raise forms.ValidationError("Amount must be greater than zero.")
        return amount
