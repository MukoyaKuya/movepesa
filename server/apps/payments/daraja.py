import hashlib
import base64
import json
from datetime import datetime, timedelta

import requests
from django.conf import settings
from django.utils import timezone

from .models import DarajaToken


class DarajaAPI:
    """
    Safaricom Daraja API client.

    Handles authentication, STK Push, transaction queries,
    and callback verification for M-Pesa payments.

    Tokens are cached in the database to minimize API calls.
    """

    def __init__(self):
        self.consumer_key = settings.DARAJA_CONSUMER_KEY
        self.consumer_secret = settings.DARAJA_CONSUMER_SECRET
        self.passkey = settings.DARAJA_PASSKEY
        self.shortcode = settings.DARAJA_SHORTCODE
        self.callback_url = settings.DARAJA_CALLBACK_URL
        self.environment = settings.DARAJA_ENVIRONMENT
        self.base_url = self._get_base_url()
        self._access_token = None

    def _get_base_url(self):
        if self.environment == 'production':
            return 'https://api.safaricom.co.ke'
        return 'https://sandbox.safaricom.co.ke'

    def _generate_access_token(self):
        """Generate OAuth access token from Safaricom."""
        url = f'{self.base_url}/oauth/v1/generate?grant_type=client_credentials'
        credentials = f'{self.consumer_key}:{self.consumer_secret}'
        encoded_credentials = base64.b64encode(credentials.encode()).decode()

        headers = {'Authorization': f'Basic {encoded_credentials}'}

        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()
        data = response.json()
        self._access_token = data.get('access_token')
        return self._access_token

    def _get_cached_token(self):
        """Retrieve a valid cached token if one exists."""
        token = DarajaToken.objects.filter(
            expires_at__gt=timezone.now()
        ).order_by('-created_at').first()
        if token:
            return token.access_token
        return None

    def _cache_token(self, access_token):
        """Cache the access token with expiry."""
        expires_at = timezone.now() + timedelta(minutes=55)  # Tokens last ~1 hour
        DarajaToken.objects.create(
            access_token=access_token,
            expires_at=expires_at,
        )
        # Clean up old tokens
        DarajaToken.objects.filter(expires_at__lte=timezone.now()).delete()

    @property
    def access_token(self):
        """Get cached or fresh access token."""
        if self._access_token:
            return self._access_token

        cached = self._get_cached_token()
        if cached:
            self._access_token = cached
            return self._access_token

        token = self._generate_access_token()
        self._cache_token(token)
        return self._access_token

    def _get_headers(self):
        return {
            'Authorization': f'Bearer {self.access_token}',
            'Content-Type': 'application/json',
        }

    def _generate_password(self, timestamp):
        """Generate the STK Push password."""
        data = f'{self.shortcode}{self.passkey}{timestamp}'
        encoded = base64.b64encode(data.encode()).decode()
        return encoded

    @staticmethod
    def _format_phone_number(phone_number):
        """
        Normalize phone number to 254 format.

        Accepts: 0712345678, +254712345678, 254712345678
        Returns: 254712345678
        """
        # Remove any non-digit characters
        cleaned = ''.join(filter(str.isdigit, phone_number))

        if cleaned.startswith('0'):
            cleaned = '254' + cleaned[1:]
        elif cleaned.startswith('254'):
            pass  # Already in correct format
        else:
            cleaned = '254' + cleaned

        return cleaned

    def stk_push(self, phone_number, amount, account_reference, transaction_desc='Payment'):
        """
        Initiate STK Push to customer's phone.

        Args:
            phone_number: Customer's M-Pesa phone number (e.g., '0712345678')
            amount: Amount to charge
            account_reference: Account/order reference visible to customer
            transaction_desc: Description of the transaction

        Returns:
            dict: Daraja API response with MerchantRequestID and CheckoutRequestID
        """
        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        password = self._generate_password(timestamp)
        formatted_phone = self._format_phone_number(phone_number)

        payload = {
            'BusinessShortCode': self.shortcode,
            'Password': password,
            'Timestamp': timestamp,
            'TransactionType': 'CustomerPayBillOnline',
            'Amount': int(amount),
            'PartyA': formatted_phone,
            'PartyB': self.shortcode,
            'PhoneNumber': formatted_phone,
            'CallBackURL': self.callback_url,
            'AccountReference': account_reference[:50],
            'TransactionDesc': transaction_desc[:50],
        }

        url = f'{self.base_url}/mpesa/stkpush/v1/processrequest'
        response = requests.post(url, json=payload, headers=self._get_headers(), timeout=60)
        response.raise_for_status()
        return response.json()

    def query_stk_status(self, checkout_request_id):
        """
        Query the status of an STK Push transaction.

        Args:
            checkout_request_id: The CheckoutRequestID from stk_push response

        Returns:
            dict: Transaction status from Daraja
        """
        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        password = self._generate_password(timestamp)

        payload = {
            'BusinessShortCode': self.shortcode,
            'Password': password,
            'Timestamp': timestamp,
            'CheckoutRequestID': checkout_request_id,
        }

        url = f'{self.base_url}/mpesa/stkpushquery/v1/query'
        response = requests.post(url, json=payload, headers=self._get_headers(), timeout=30)
        response.raise_for_status()
        return response.json()

    def verify_callback(self, callback_data):
        """
        Process and verify the callback from Safaricom.

        Returns:
            dict: Processed callback data with transaction status
        """
        if not isinstance(callback_data, dict):
            callback_data = json.loads(callback_data)

        body = callback_data.get('Body', {})
        stk_callback = body.get('stkCallback', {})

        result_code = stk_callback.get('ResultCode', 1)
        result_desc = stk_callback.get('ResultDesc', '')

        is_success = result_code == 0
        metadata = {}

        callback_metadata = stk_callback.get('CallbackMetadata', {})
        if callback_metadata:
            for item in callback_metadata.get('Item', []):
                name = item.get('Name')
                value = item.get('Value')
                if name and value is not None:
                    metadata[name] = value

        return {
            'merchant_request_id': stk_callback.get('MerchantRequestID', ''),
            'checkout_request_id': stk_callback.get('CheckoutRequestID', ''),
            'result_code': result_code,
            'result_desc': result_desc,
            'is_success': is_success,
            'receipt_number': metadata.get('MpesaReceiptNumber', ''),
            'transaction_date': metadata.get('TransactionDate', ''),
            'phone_number': metadata.get('PhoneNumber', ''),
            'amount': metadata.get('Amount', 0),
        }
