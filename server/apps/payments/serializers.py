from rest_framework import serializers
from .models import Transaction, PaymentLink, WebhookEndpoint


class TransactionSerializer(serializers.ModelSerializer):
    """Serialize transaction data."""

    class Meta:
        model = Transaction
        fields = (
            'id', 'transaction_type', 'amount', 'phone_number',
            'account_reference', 'transaction_desc', 'status',
            'merchant_request_id', 'checkout_request_id',
            'receipt_number', 'result_code', 'result_desc',
            'reconciliation_attempts', 'reconciled_at',
            'created_at', 'updated_at',
        )
        read_only_fields = (
            'id', 'status', 'merchant_request_id', 'checkout_request_id',
            'receipt_number', 'result_code', 'result_desc',
            'callback_data', 'reconciliation_attempts', 'reconciled_at',
            'created_at', 'updated_at',
        )


class STKPushRequestSerializer(serializers.Serializer):
    """Serializer for initiating an STK Push payment."""

    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=1)
    phone_number = serializers.CharField(max_length=15)
    account_reference = serializers.CharField(max_length=50)
    transaction_desc = serializers.CharField(max_length=255, required=False, default='Payment')


class STKPushQuerySerializer(serializers.Serializer):
    """Serializer for querying an STK Push status."""

    checkout_request_id = serializers.CharField(max_length=100)


class PaymentLinkSerializer(serializers.ModelSerializer):
    """Serialize payment link data."""

    url = serializers.SerializerMethodField()

    class Meta:
        model = PaymentLink
        fields = (
            'id', 'amount', 'title', 'description', 'slug',
            'url', 'is_active', 'max_uses', 'use_count',
            'created_at', 'expires_at',
        )
        read_only_fields = ('id', 'slug', 'url', 'use_count', 'created_at')

    def get_url(self, obj):
        request = self.context.get('request')
        if request:
            return request.build_absolute_uri(f'/pay/{obj.slug}/')
        return f'/pay/{obj.slug}/'


class WebhookEndpointSerializer(serializers.ModelSerializer):
    """Serialize webhook endpoint data."""

    class Meta:
        model = WebhookEndpoint
        fields = ('id', 'url', 'secret', 'is_active', 'events', 'created_at')
        read_only_fields = ('id', 'secret', 'created_at')


class ReconciliationResultSerializer(serializers.Serializer):
    """Serializer for reconciliation result response."""

    id = serializers.UUIDField()
    status = serializers.CharField()
    previous_status = serializers.CharField()
    receipt_number = serializers.CharField(allow_blank=True)
    result_code = serializers.CharField(allow_blank=True)
    result_desc = serializers.CharField(allow_blank=True)
    reconciliation_attempts = serializers.IntegerField()
    message = serializers.CharField()
