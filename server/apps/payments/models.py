import uuid
from django.db import models
from django.conf import settings


class Transaction(models.Model):
    """Record of each payment transaction processed through Daraja API."""

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        REQUESTED = 'requested', 'Requested'
        SUCCESS = 'success', 'Success'
        FAILED = 'failed', 'Failed'
        CANCELLED = 'cancelled', 'Cancelled'

    class TransactionType(models.TextChoices):
        STK_PUSH = 'stk_push', 'STK Push'
        B2C = 'b2c', 'Business to Customer'
        C2B = 'c2b', 'Customer to Business'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='transactions',
    )
    transaction_type = models.CharField(
        max_length=20,
        choices=TransactionType.choices,
        default=TransactionType.STK_PUSH,
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    phone_number = models.CharField(max_length=15)
    account_reference = models.CharField(max_length=50)
    transaction_desc = models.CharField(max_length=255, blank=True, default='')

    # Daraja response data
    merchant_request_id = models.CharField(max_length=100, blank=True, default='')
    checkout_request_id = models.CharField(max_length=100, blank=True, default='')
    response_code = models.CharField(max_length=10, blank=True, default='')
    response_description = models.TextField(blank=True, default='')
    receipt_number = models.CharField(max_length=50, blank=True, default='')
    result_code = models.CharField(max_length=10, blank=True, default='')
    result_desc = models.TextField(blank=True, default='')

    # Callback data
    callback_data = models.JSONField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )

    # Reconciliation tracking (auto-recovery for missed callbacks)
    reconciliation_attempts = models.PositiveSmallIntegerField(default=0)
    reconciled_at = models.DateTimeField(null=True, blank=True)

    # Metadata
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Transaction'
        verbose_name_plural = 'Transactions'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.receipt_number or self.id} - {self.amount} KES - {self.status}"


class PaymentLink(models.Model):
    """Shareable payment links for collecting payments without API integration."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='payment_links',
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, default='')

    slug = models.SlugField(unique=True, max_length=20)
    is_active = models.BooleanField(default=True)
    max_uses = models.PositiveIntegerField(default=0)  # 0 = unlimited
    use_count = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'Payment Link'
        verbose_name_plural = 'Payment Links'

    def __str__(self):
        return f"{self.title} - {self.amount} KES"


class WebhookEndpoint(models.Model):
    """Registered webhook URLs for receiving payment callbacks."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='webhooks',
    )
    url = models.URLField(max_length=500)
    secret = models.CharField(max_length=100, blank=True, default='')
    is_active = models.BooleanField(default=True)
    events = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Webhook Endpoint'
        verbose_name_plural = 'Webhook Endpoints'

    def __str__(self):
        return f"{self.user.email} - {self.url}"


class DarajaToken(models.Model):
    """Cache for Daraja API OAuth tokens."""

    access_token = models.TextField()
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Daraja Token'
        verbose_name_plural = 'Daraja Tokens'
