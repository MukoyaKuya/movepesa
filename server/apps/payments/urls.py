from django.urls import path
from . import views

urlpatterns = [
    # STK Push
    path('payments/stk-push/', views.STKPushView.as_view(), name='stk-push'),
    path('payments/stk-push/query/', views.STKPushQueryView.as_view(), name='stk-push-query'),

    # Transactions
    path('transactions/', views.TransactionListView.as_view(), name='transaction-list'),
    path('transactions/<uuid:pk>/', views.TransactionDetailView.as_view(), name='transaction-detail'),

    # Payment Links
    path('payment-links/', views.PaymentLinkListCreateView.as_view(), name='payment-link-list'),
    path('payment-links/<uuid:pk>/', views.PaymentLinkDetailView.as_view(), name='payment-link-detail'),

    # Webhooks
    path('webhooks/', views.WebhookListCreateView.as_view(), name='webhook-list'),
    path('webhooks/<uuid:pk>/', views.WebhookDetailView.as_view(), name='webhook-detail'),

    # Daraja Callback
    path('daraja/callback/', views.DarajaCallbackView.as_view(), name='daraja-callback'),

    # Reconciliation
    path('payments/reconciliation/', views.ReconciliationView.as_view(), name='reconciliation-list'),
    path('payments/reconciliation/<uuid:pk>/', views.ReconciliationView.as_view(), name='reconciliation-detail'),
]
