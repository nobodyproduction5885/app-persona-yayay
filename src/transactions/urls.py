from django.urls import path

from . import views

app_name = "transactions"

urlpatterns = [
    path("", views.transactions_list, name="transactions_list"),
    path("<int:transaction_id>/", views.transaction_detail, name="transaction_detail"),
    path("create/", views.transaction_create, name="transaction_create"),
    path("purchase/", views.purchase_tokens, name="purchase_tokens"),  # Add purchase URL
    path("cash-out/", views.cash_out_tokens, name="cash_out_tokens"),  # Add cash-out URL
    path("update/<int:transaction_id>/", views.transaction_update, name="transaction_update"),
    path("delete/<int:transaction_id>/", views.transaction_delete, name="transaction_delete"),
    path("earn/", views.earn_tokens, name="earn_tokens"),
]
