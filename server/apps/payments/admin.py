from django.contrib import admin
from .models import Transaction, PaymentLink, WebhookEndpoint, DarajaToken


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ('receipt_number', 'user', 'amount', 'transaction_type', 'status', 'phone_number', 'created_at')
    search_fields = ('receipt_number', 'phone_number', 'user__email', 'account_reference')
    list_filter = ('status', 'transaction_type', 'created_at')


@admin.register(PaymentLink)
class PaymentLinkAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'amount', 'slug', 'is_active', 'use_count', 'created_at')
    search_fields = ('title', 'slug', 'user__email')
    list_filter = ('is_active',)


@admin.register(WebhookEndpoint)
class WebhookEndpointAdmin(admin.ModelAdmin):
    list_display = ('user', 'url', 'is_active', 'created_at')
    search_fields = ('url', 'user__email')


@admin.register(DarajaToken)
class DarajaTokenAdmin(admin.ModelAdmin):
    list_display = ('access_token', 'expires_at', 'created_at')
