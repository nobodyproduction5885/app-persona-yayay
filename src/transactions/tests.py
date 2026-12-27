from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import TokenTransaction

User = get_user_model()


class TokenTransactionTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser5", email="test5@example.com", password="testpassword"
        )
        self.transaction = TokenTransaction.objects.create(
            user=self.user, amount=100, transaction_type="purchase"
        )

    def test_transaction_creation(self):
        self.assertEqual(self.transaction.amount, 100)
        self.assertEqual(self.transaction.transaction_type, "purchase")

    def test_token_purchase_view(self):
        self.client.login(username="testuser5", password="testpassword")
        response = self.client.post(reverse("transactions:purchase_tokens"), {"amount": 50})
        self.assertEqual(response.status_code, 302)  # Redirect after successful purchase
        self.user.refresh_from_db()
        self.assertEqual(self.user.token_balance, 50)  # Ensure balance is updated

    def test_cash_out(self):
        # Set up initial balance
        self.user.token_balance = 100
        self.user.save()
        self.client.login(username="testuser5", password="testpassword")
        response = self.client.post(reverse("transactions:cash_out_tokens"), {"amount": 50})
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertEqual(self.user.token_balance, 50)  # Ensure balance is deducted correctly

    @override_settings(TREASURY_CASH_OUT_LIMIT=Decimal("150.00"))
    def test_cash_out_respects_treasury_limit(self):
        self.user.token_balance = Decimal("500.00")
        self.user.save()
        self.client.login(username="testuser5", password="testpassword")

        response = self.client.post(
            reverse("transactions:cash_out_tokens"),
            {"amount": "400.00"},
        )

        self.assertEqual(response.status_code, 302)

        self.user.refresh_from_db()
        self.assertEqual(self.user.token_balance, Decimal("350.00"))

        cash_out_transaction = TokenTransaction.objects.filter(
            user=self.user, transaction_type="cash_out"
        ).latest("created_at")
        self.assertEqual(cash_out_transaction.amount, Decimal("-150.00"))

    def test_negative_spend_amount_rejected(self):
        self.user.token_balance = Decimal("25.00")
        self.user.save()
        self.client.login(username="testuser5", password="testpassword")

        response = self.client.post(reverse("transactions:transaction_create"), {"amount": -10})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Amount must be greater than zero.")
        self.user.refresh_from_db()
        self.assertEqual(self.user.token_balance, Decimal("25.00"))
        self.assertFalse(
            TokenTransaction.objects.filter(user=self.user, transaction_type="spend").exists()
        )

    def test_transaction_create_rejects_overspend(self):
        self.user.token_balance = Decimal("15.00")
        self.user.save()
        self.client.login(username="testuser5", password="testpassword")

        response = self.client.post(reverse("transactions:transaction_create"), {"amount": 40})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Insufficient token balance.")
        self.user.refresh_from_db()
        self.assertEqual(self.user.token_balance, Decimal("15.00"))
        self.assertFalse(
            TokenTransaction.objects.filter(user=self.user, transaction_type="spend").exists()
        )

    def test_transaction_update_adjusts_balance(self):
        self.user.token_balance = Decimal("100.00")
        self.user.save()
        self.client.login(username="testuser5", password="testpassword")

        create_response = self.client.post(
            reverse("transactions:transaction_create"), {"amount": 40}
        )
        self.assertEqual(create_response.status_code, 302)
        spend_transaction = TokenTransaction.objects.filter(
            user=self.user, transaction_type="spend"
        ).latest("created_at")
        self.user.refresh_from_db()
        self.assertEqual(self.user.token_balance, Decimal("60.00"))

        update_response = self.client.post(
            reverse("transactions:transaction_update", args=[spend_transaction.id]),
            {"amount": 55},
        )
        self.assertEqual(update_response.status_code, 302)
        self.user.refresh_from_db()
        spend_transaction.refresh_from_db()
        self.assertEqual(spend_transaction.amount, Decimal("55"))
        self.assertEqual(self.user.token_balance, Decimal("45.00"))

    def test_transaction_update_rejects_excessive_increase(self):
        self.user.token_balance = Decimal("80.00")
        self.user.save()
        self.client.login(username="testuser5", password="testpassword")

        self.client.post(reverse("transactions:transaction_create"), {"amount": 50})
        spend_transaction = TokenTransaction.objects.filter(
            user=self.user, transaction_type="spend"
        ).latest("created_at")
        self.user.refresh_from_db()
        self.assertEqual(self.user.token_balance, Decimal("30.00"))

        response = self.client.post(
            reverse("transactions:transaction_update", args=[spend_transaction.id]),
            {"amount": 100},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Insufficient token balance to increase this spend.")
        self.user.refresh_from_db()
        spend_transaction.refresh_from_db()
        self.assertEqual(spend_transaction.amount, Decimal("50"))
        self.assertEqual(self.user.token_balance, Decimal("30.00"))

    def test_transaction_delete_refunds_balance(self):
        self.user.token_balance = Decimal("70.00")
        self.user.save()
        self.client.login(username="testuser5", password="testpassword")

        self.client.post(reverse("transactions:transaction_create"), {"amount": 20})
        spend_transaction = TokenTransaction.objects.filter(
            user=self.user, transaction_type="spend"
        ).latest("created_at")

        delete_url = reverse("transactions:transaction_delete", args=[spend_transaction.id])
        response_get = self.client.get(delete_url)
        self.assertEqual(response_get.status_code, 200)

        response_post = self.client.post(delete_url)
        self.assertEqual(response_post.status_code, 302)

        self.user.refresh_from_db()
        self.assertEqual(self.user.token_balance, Decimal("70.00"))
        self.assertFalse(TokenTransaction.objects.filter(id=spend_transaction.id).exists())
