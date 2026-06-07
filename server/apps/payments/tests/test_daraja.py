"""
Comprehensive tests for the DarajaAPI client.

Covers:
- Phone number formatting (static method, all input variants)
- Token caching (in-memory, DB-backed, expiry)
- STK Push initiation (success, HTTP errors)
- STK Push status query (success, errors)
- Callback verification (success, failure, edge cases)
- Environment switching (sandbox vs. production)
- Password generation
"""

import json
from datetime import timedelta

import pytest
import responses
from django.test.utils import override_settings
from django.utils import timezone

from apps.payments.models import DarajaToken
from apps.payments.daraja import DarajaAPI


# =========================================================================
# Phone Number Formatting
# =========================================================================

class TestPhoneFormatting:
    """_format_phone_number is a static method — no mocking needed."""

    @pytest.mark.parametrize('input_phone,expected', [
        # Standard Kenyan formats
        ('0712345678', '254712345678'),       # Leading 0
        ('0112345678', '254112345678'),       # Leading 0 (Safaricom new prefix)
        ('+254712345678', '254712345678'),    # International with +
        ('254712345678', '254712345678'),     # Already correct
        # Without country code
        ('712345678', '254712345678'),        # Just the number
        # With spaces, dashes, parens
        ('+254 712 345 678', '254712345678'), # Spaces
        ('+254-712-345-678', '254712345678'), # Dashes
        ('(254) 712-345-678', '254712345678'),# Mixed
        ('  +254712345678  ', '254712345678'),# Leading/trailing whitespace
        # Edge cases
        ('', '254'),                            # Empty string → just prefix
        ('0', '254'),                          # Single digit 0
        ('+254', '254'),                       # Just country code
    ])
    def test_format_variants(self, input_phone, expected):
        assert DarajaAPI._format_phone_number(input_phone) == expected

    def test_strips_letters(self):
        """Non-digit characters other than common separators are stripped."""
        assert DarajaAPI._format_phone_number('0712ABC345678') == '254712345678'

    def test_strips_all_non_digits(self):
        assert DarajaAPI._format_phone_number('+254 (0712) 345-678 ext.99') == '254071234567899'

    def test_very_long_number(self):
        """Long strings with many non-digits get cleaned and prefixed."""
        result = DarajaAPI._format_phone_number('+' * 50 + '254712345678')
        assert result == '254712345678'


# =========================================================================
# Environment & Base URL
# =========================================================================

class TestEnvironment:

    def test_sandbox_url(self, api):
        assert api._get_base_url() == 'https://sandbox.safaricom.co.ke'

    def test_production_url(self, api_production):
        assert api_production._get_base_url() == 'https://api.safaricom.co.ke'

    def test_shortcode_from_settings(self, api):
        assert api.shortcode == '174379'

    def test_callback_url_from_settings(self, api):
        assert api.callback_url == 'https://example.com/api/daraja/callback/'


# =========================================================================
# Password Generation
# =========================================================================

class TestPasswordGeneration:

    def test_generates_valid_base64(self, api):
        """Password should be a valid base64-encoded string."""
        password = api._generate_password('20250607150000')
        assert isinstance(password, str)
        assert len(password) > 0
        # Can decode back
        import base64
        decoded = base64.b64decode(password).decode()
        assert decoded.startswith(api.shortcode)


# =========================================================================
# Token Caching
# =========================================================================

class TestTokenCaching:
    """
    Tests for the 3-layer token cache:
      1. In-memory (_access_token attribute)
      2. Database (DarajaToken model)
      3. Fresh generation via HTTP
    """

    @responses.activate
    def test_generate_fresh_token(self, api, db):
        """When no cache exists, a fresh token is fetched via HTTP."""
        DarajaToken.objects.all().delete()

        responses.get(
            'https://sandbox.safaricom.co.ke/oauth/v1/generate'
            '?grant_type=client_credentials',
            json={'access_token': 'fresh_token_abc123', 'expires_in': '3599'},
            status=200,
        )

        token = api.access_token
        assert token == 'fresh_token_abc123'

    @responses.activate
    def test_in_memory_cache_used(self, api, db):
        """Once fetched, the token is cached in memory for subsequent calls."""
        DarajaToken.objects.all().delete()

        responses.get(
            'https://sandbox.safaricom.co.ke/oauth/v1/generate'
            '?grant_type=client_credentials',
            json={'access_token': 'token_123', 'expires_in': '3599'},
            status=200,
        )

        # First call → fetches from HTTP
        token1 = api.access_token
        assert token1 == 'token_123'
        assert len(responses.calls) == 1

        # Second call → uses in-memory cache
        token2 = api.access_token
        assert token2 == 'token_123'
        # No additional HTTP call
        assert len(responses.calls) == 1

    @responses.activate
    def test_db_cache_used_on_fresh_instance(self, db):
        """
        A new DarajaAPI instance should use a valid DB-cached token
        rather than making an HTTP call.
        """
        # Pre-populate the DB with a valid token
        DarajaToken.objects.create(
            access_token='db_cached_token',
            expires_at=timezone.now() + timedelta(minutes=30),
        )

        # Create a *new* API instance with test settings (no in-memory cache)
        with override_settings(
            DARAJA_CONSUMER_KEY='test_consumer_key',
            DARAJA_CONSUMER_SECRET='test_consumer_secret',
            DARAJA_PASSKEY='test_passkey',
            DARAJA_SHORTCODE='174379',
            DARAJA_CALLBACK_URL='https://example.com/api/daraja/callback/',
            DARAJA_ENVIRONMENT='sandbox',
        ):
            api2 = DarajaAPI()
            token = api2.access_token

        assert token == 'db_cached_token'
        # No HTTP call was made
        assert len(responses.calls) == 0

    @responses.activate
    def test_expired_db_token_not_used(self, api, db):
        """
        An expired DB token should be ignored, forcing a fresh HTTP fetch.
        """
        DarajaToken.objects.create(
            access_token='expired_token',
            expires_at=timezone.now() - timedelta(minutes=5),
        )

        responses.get(
            'https://sandbox.safaricom.co.ke/oauth/v1/generate'
            '?grant_type=client_credentials',
            json={'access_token': 'fresh_token_xyz', 'expires_in': '3599'},
            status=200,
        )

        token = api.access_token
        assert token == 'fresh_token_xyz'

    @responses.activate
    def test_token_cached_to_db_after_fetch(self, api, db):
        """After fetching a fresh token, it should be saved to the DB."""
        responses.get(
            'https://sandbox.safaricom.co.ke/oauth/v1/generate'
            '?grant_type=client_credentials',
            json={'access_token': 'new_token', 'expires_in': '3599'},
            status=200,
        )

        api.access_token  # triggers fetch + cache

        assert DarajaToken.objects.count() >= 1
        cached = DarajaToken.objects.order_by('-created_at').first()
        assert cached.access_token == 'new_token'

    @responses.activate
    def test_old_tokens_cleaned_on_cache(self, api, db):
        """When caching a new token, expired old ones are deleted."""
        # Create one expired token (no valid token so fresh fetch is forced)
        DarajaToken.objects.create(
            access_token='old_expired',
            expires_at=timezone.now() - timedelta(hours=1),
        )

        responses.get(
            'https://sandbox.safaricom.co.ke/oauth/v1/generate'
            '?grant_type=client_credentials',
            json={'access_token': 'brand_new', 'expires_in': '3599'},
            status=200,
        )

        api.access_token  # triggers fetch + cache + cleanup

        # Expired token should be gone, new token should exist
        assert DarajaToken.objects.filter(access_token='old_expired').count() == 0
        assert DarajaToken.objects.filter(access_token='brand_new').count() == 1


# =========================================================================
# STK Push
# =========================================================================

class TestSTKPush:

    @responses.activate
    def test_successful_stk_push(self, api, db):
        """A successful STK Push returns the expected Daraja response."""
        # Mock token generation
        responses.get(
            'https://sandbox.safaricom.co.ke/oauth/v1/generate'
            '?grant_type=client_credentials',
            json={'access_token': 'test_token', 'expires_in': '3599'},
            status=200,
        )

        # Mock STK Push response
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpush/v1/processrequest',
            json={
                'MerchantRequestID': '29115-34620561-1',
                'CheckoutRequestID': 'ws_CO_070620251500001234',
                'ResponseCode': '0',
                'ResponseDescription': 'Success. Request accepted for processing',
                'CustomerMessage': 'Success. Request accepted for processing',
            },
            status=200,
        )

        result = api.stk_push(
            phone_number='0712345678',
            amount=1000,
            account_reference='INV-001',
            transaction_desc='Test payment',
        )

        assert result['MerchantRequestID'] == '29115-34620561-1'
        assert result['CheckoutRequestID'] == 'ws_CO_070620251500001234'
        assert result['ResponseCode'] == '0'

        # Verify the request payload
        sent_payload = json.loads(responses.calls[1].request.body)
        assert sent_payload['Amount'] == 1000
        assert sent_payload['PhoneNumber'] == '254712345678'
        assert sent_payload['AccountReference'] == 'INV-001'
        assert sent_payload['TransactionDesc'] == 'Test payment'

    @responses.activate
    def test_stk_push_with_default_transaction_desc(self, api, db):
        """transaction_desc should default to 'Payment'."""
        responses.get(
            'https://sandbox.safaricom.co.ke/oauth/v1/generate'
            '?grant_type=client_credentials',
            json={'access_token': 'tok', 'expires_in': '3599'},
            status=200,
        )
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpush/v1/processrequest',
            json={'ResponseCode': '0', 'MerchantRequestID': '123', 'CheckoutRequestID': '456'},
            status=200,
        )

        api.stk_push(phone_number='0712345678', amount=500, account_reference='REF')

        sent_payload = json.loads(responses.calls[1].request.body)
        assert sent_payload['TransactionDesc'] == 'Payment'

    @responses.activate
    def test_stk_push_account_reference_truncated(self, api, db):
        """AccountReference should be truncated to 50 characters."""
        responses.get(
            'https://sandbox.safaricom.co.ke/oauth/v1/generate'
            '?grant_type=client_credentials',
            json={'access_token': 'tok', 'expires_in': '3599'},
            status=200,
        )
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpush/v1/processrequest',
            json={'ResponseCode': '0', 'MerchantRequestID': '123', 'CheckoutRequestID': '456'},
            status=200,
        )

        long_ref = 'A' * 100
        api.stk_push(phone_number='0712345678', amount=500, account_reference=long_ref)

        sent_payload = json.loads(responses.calls[1].request.body)
        assert len(sent_payload['AccountReference']) == 50

    @responses.activate
    def test_stk_push_http_error(self, api, db):
        """A 500 error from Daraja should raise an exception."""
        responses.get(
            'https://sandbox.safaricom.co.ke/oauth/v1/generate'
            '?grant_type=client_credentials',
            json={'access_token': 'tok', 'expires_in': '3599'},
            status=200,
        )
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpush/v1/processrequest',
            body='Internal Server Error',
            status=500,
        )

        with pytest.raises(Exception, match='500'):
            api.stk_push(phone_number='0712345678', amount=500, account_reference='REF')

    @responses.activate
    def test_stk_push_timeout_propagates(self, api, db):
        """A timeout from the requests library should propagate as an exception."""
        responses.get(
            'https://sandbox.safaricom.co.ke/oauth/v1/generate'
            '?grant_type=client_credentials',
            json={'access_token': 'tok', 'expires_in': '3599'},
            status=200,
        )

        from requests.exceptions import Timeout
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpush/v1/processrequest',
            body=Timeout('Connection timed out'),
        )

        with pytest.raises(Timeout):
            api.stk_push(phone_number='0712345678', amount=100, account_reference='REF')


# =========================================================================
# STK Push Query
# =========================================================================

class TestSTKPushQuery:

    @responses.activate
    def test_successful_query(self, api, db):
        """Querying a completed transaction returns its status."""
        responses.get(
            'https://sandbox.safaricom.co.ke/oauth/v1/generate'
            '?grant_type=client_credentials',
            json={'access_token': 'tok', 'expires_in': '3599'},
            status=200,
        )
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpushquery/v1/query',
            json={
                'ResponseCode': '0',
                'ResponseDescription': 'The service request has been processed successfully',
                'MerchantRequestID': '29115-34620561-1',
                'CheckoutRequestID': 'ws_CO_070620251500001234',
                'ResultCode': '0',
                'ResultDesc': 'The service request is processed successfully.',
            },
            status=200,
        )

        result = api.query_stk_status('ws_CO_070620251500001234')

        assert result['ResponseCode'] == '0'
        assert result['ResultCode'] == '0'
        assert result['CheckoutRequestID'] == 'ws_CO_070620251500001234'

    @responses.activate
    def test_query_failed_transaction(self, api, db):
        """Querying a failed transaction returns the failure result code."""
        responses.get(
            'https://sandbox.safaricom.co.ke/oauth/v1/generate'
            '?grant_type=client_credentials',
            json={'access_token': 'tok', 'expires_in': '3599'},
            status=200,
        )
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpushquery/v1/query',
            json={
                'ResponseCode': '0',
                'ResultCode': '1032',
                'ResultDesc': 'Request cancelled by user',
            },
            status=200,
        )

        result = api.query_stk_status('ws_CO_cancelled')

        assert result['ResultCode'] == '1032'
        assert 'cancelled' in result['ResultDesc']

    @responses.activate
    def test_query_network_error(self, api, db):
        """Network errors during query should raise."""
        responses.get(
            'https://sandbox.safaricom.co.ke/oauth/v1/generate'
            '?grant_type=client_credentials',
            json={'access_token': 'tok', 'expires_in': '3599'},
            status=200,
        )
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpushquery/v1/query',
            body='Service Unavailable',
            status=503,
        )

        with pytest.raises(Exception, match='503'):
            api.query_stk_status('ws_CO_timeout')


# =========================================================================
# Callback Verification
# =========================================================================

class TestCallbackVerification:

    def test_successful_callback(self, api):
        """A successful callback with full metadata is parsed correctly."""
        callback = {
            'Body': {
                'stkCallback': {
                    'MerchantRequestID': '29115-34620561-1',
                    'CheckoutRequestID': 'ws_CO_070620251500001234',
                    'ResultCode': 0,
                    'ResultDesc': 'The service request is processed successfully.',
                    'CallbackMetadata': {
                        'Item': [
                            {'Name': 'Amount', 'Value': 1000.00},
                            {'Name': 'MpesaReceiptNumber', 'Value': 'NLE71H7G87'},
                            {'Name': 'TransactionDate', 'Value': '20250607150045'},
                            {'Name': 'PhoneNumber', 'Value': 254712345678},
                        ]
                    },
                }
            }
        }

        result = api.verify_callback(callback)

        assert result['is_success'] is True
        assert result['result_code'] == 0
        assert result['receipt_number'] == 'NLE71H7G87'
        assert result['amount'] == 1000.00
        assert result['phone_number'] == 254712345678
        assert result['transaction_date'] == '20250607150045'
        assert result['merchant_request_id'] == '29115-34620561-1'
        assert result['checkout_request_id'] == 'ws_CO_070620251500001234'

    def test_failed_callback(self, api):
        """A callback with non-zero ResultCode is marked as failure."""
        callback = {
            'Body': {
                'stkCallback': {
                    'MerchantRequestID': '29115-34620561-2',
                    'CheckoutRequestID': 'ws_CO_failed',
                    'ResultCode': 1032,
                    'ResultDesc': 'Request cancelled by user',
                    'CallbackMetadata': {
                        'Item': [
                            {'Name': 'Amount', 'Value': 500.00},
                            {'Name': 'PhoneNumber', 'Value': 254712345678},
                        ]
                    },
                }
            }
        }

        result = api.verify_callback(callback)

        assert result['is_success'] is False
        assert result['result_code'] == 1032
        assert result['result_desc'] == 'Request cancelled by user'

    def test_callback_without_metadata(self, api):
        """A callback with no CallbackMetadata should still parse cleanly."""
        callback = {
            'Body': {
                'stkCallback': {
                    'MerchantRequestID': '29115-34620561-3',
                    'CheckoutRequestID': 'ws_CO_no_meta',
                    'ResultCode': 0,
                    'ResultDesc': 'Success',
                }
            }
        }

        result = api.verify_callback(callback)

        assert result['is_success'] is True
        assert result['receipt_number'] == ''
        assert result['amount'] == 0
        assert result['phone_number'] == ''

    def test_callback_as_json_string(self, api):
        """Callbacks can arrive as JSON strings and should be parsed."""
        callback_str = json.dumps({
            'Body': {
                'stkCallback': {
                    'MerchantRequestID': '29115-34620561-4',
                    'CheckoutRequestID': 'ws_CO_string',
                    'ResultCode': 0,
                    'ResultDesc': 'Success',
                    'CallbackMetadata': {
                        'Item': [
                            {'Name': 'MpesaReceiptNumber', 'Value': 'STR123'},
                        ]
                    },
                }
            }
        })

        result = api.verify_callback(callback_str)

        assert result['is_success'] is True
        assert result['receipt_number'] == 'STR123'

    def test_callback_with_duplicate_metadata_items(self, api):
        """If metadata has duplicate names, last one wins (natural dict behavior)."""
        callback = {
            'Body': {
                'stkCallback': {
                    'MerchantRequestID': 'dup_test',
                    'CheckoutRequestID': 'ws_CO_dup',
                    'ResultCode': 0,
                    'ResultDesc': 'Success',
                    'CallbackMetadata': {
                        'Item': [
                            {'Name': 'Amount', 'Value': 100},
                            {'Name': 'Amount', 'Value': 200},  # Should overwrite
                        ]
                    },
                }
            }
        }

        result = api.verify_callback(callback)

        assert result['amount'] == 200

    def test_callback_null_metadata_value(self, api):
        """Items with null values should be skipped (not crash)."""
        callback = {
            'Body': {
                'stkCallback': {
                    'MerchantRequestID': 'null_test',
                    'CheckoutRequestID': 'ws_CO_null',
                    'ResultCode': 0,
                    'ResultDesc': 'Success',
                    'CallbackMetadata': {
                        'Item': [
                            {'Name': 'Amount', 'Value': None},
                            {'Name': 'MpesaReceiptNumber', 'Value': 'REC123'},
                        ]
                    },
                }
            }
        }

        result = api.verify_callback(callback)

        assert result['amount'] == 0  # Default since null was skipped
        assert result['receipt_number'] == 'REC123'

    def test_callback_empty_body(self, api):
        """A completely empty callback should not crash."""
        result = api.verify_callback({'Body': {'stkCallback': {}}})
        assert result['is_success'] is False
        assert result['result_code'] == 1  # Default when missing
        assert result['receipt_number'] == ''

    def test_callback_unknown_result_code(self, api):
        """An unexpected ResultCode should still be captured."""
        callback = {
            'Body': {
                'stkCallback': {
                    'MerchantRequestID': 'unknown_code',
                    'CheckoutRequestID': 'ws_CO_unknown',
                    'ResultCode': 9999,
                    'ResultDesc': 'Some unexpected error',
                }
            }
        }

        result = api.verify_callback(callback)

        assert result['is_success'] is False
        assert result['result_code'] == 9999
        assert result['result_desc'] == 'Some unexpected error'


# =========================================================================
# Integration: End-to-End Phone → STK Push
# =========================================================================

class TestPhoneToSTKPushIntegration:

    @responses.activate
    def test_all_phone_formats_work_in_stk_push(self, api, db):
        """
        Verify that various phone number formats are all normalized
        correctly in the actual STK Push payload.
        """
        responses.get(
            'https://sandbox.safaricom.co.ke/oauth/v1/generate'
            '?grant_type=client_credentials',
            json={'access_token': 'tok', 'expires_in': '3599'},
            status=200,
        )

        phone_variants = [
            '0712345678',
            '+254712345678',
            '254712345678',
            '+254 712 345 678',
        ]

        for variant in phone_variants:
            responses.add(
                responses.POST,
                'https://sandbox.safaricom.co.ke/mpesa/stkpush/v1/processrequest',
                json={'ResponseCode': '0', 'MerchantRequestID': 'm', 'CheckoutRequestID': 'c'},
                status=200,
            )

            api.stk_push(phone_number=variant, amount=500, account_reference='INTEGRATION')

            sent = json.loads(responses.calls[-1].request.body)
            assert sent['PhoneNumber'] == '254712345678', f'Failed for input {variant}'
            assert sent['PartyA'] == '254712345678', f'Failed for input {variant}'


# =========================================================================
# Edge Cases & Error Handling
# =========================================================================

class TestErrorHandling:

    @responses.activate
    def test_token_generation_http_error(self, api, db):
        """If token generation fails, the error is propagated."""
        # Ensure no cached token
        DarajaToken.objects.all().delete()

        responses.get(
            'https://sandbox.safaricom.co.ke/oauth/v1/generate'
            '?grant_type=client_credentials',
            body='Unauthorized',
            status=401,
        )

        with pytest.raises(Exception, match='401'):
            _ = api.access_token

    def test_headers_include_bearer_token(self, api):
        """_get_headers should include the Bearer token."""
        # Set a mock token in memory
        api._access_token = 'test_bearer_token'

        headers = api._get_headers()

        assert headers['Authorization'] == 'Bearer test_bearer_token'
        assert headers['Content-Type'] == 'application/json'

    def test_cache_token_with_expiry(self, api, db):
        """_cache_token creates a record with the correct expiry window."""
        api._cache_token('cache_me')

        token_record = DarajaToken.objects.filter(access_token='cache_me').first()
        assert token_record is not None

        # Expiry should be ~55 minutes from now
        expected_expiry = timezone.now() + timedelta(minutes=55)
        diff = abs((token_record.expires_at - expected_expiry).total_seconds())
        assert diff < 60  # Within 1 minute tolerance

    @responses.activate
    def test_authentication_is_called_before_stk_push(self, api, db):
        """The token endpoint must be called before the STK Push endpoint."""
        responses.get(
            'https://sandbox.safaricom.co.ke/oauth/v1/generate'
            '?grant_type=client_credentials',
            json={'access_token': 'ordered_tok', 'expires_in': '3599'},
            status=200,
        )
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpush/v1/processrequest',
            json={'ResponseCode': '0', 'MerchantRequestID': '123', 'CheckoutRequestID': '456'},
            status=200,
        )

        api.stk_push(phone_number='0712345678', amount=100, account_reference='ORDER')

        # First call should be auth, second should be STK Push
        assert len(responses.calls) == 2
        assert 'oauth/v1/generate' in responses.calls[0].request.url
        assert 'stkpush/v1/processrequest' in responses.calls[1].request.url
