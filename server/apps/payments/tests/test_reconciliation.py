"""
Tests for the STK Push Reconciliation view.

Covers:
- GET  /api/payments/reconciliation/        → List pending transactions
- POST /api/payments/reconciliation/        → Bulk reconcile all pending
- POST /api/payments/reconciliation/<pk>/   → Reconcile a single transaction
  - ResultCode 0   → success
  - ResultCode 1037 → timeout (retry)
  - Other code     → failure
  - Network error  → 502
  - Not found      → 404
  - Missing checkout_request_id → 400
- Unauthenticated access → 401
"""

import uuid
from datetime import timedelta

import pytest
import responses
from django.test.utils import override_settings
from django.utils import timezone

from apps.payments.models import Transaction


# =========================================================================
# Fixtures
# =========================================================================

@pytest.fixture
def user(django_user_model):
    """Create a test user."""
    return django_user_model.objects.create_user(
        username='testuser',
        email='test@example.com',
        password='testpass123',
    )


@pytest.fixture
def other_user(django_user_model):
    """A different user, for isolation tests."""
    return django_user_model.objects.create_user(
        username='otheruser',
        email='other@example.com',
        password='testpass456',
    )


@pytest.fixture
def client():
    """Return a DRF test client (not the default Django client)."""
    from rest_framework.test import APIClient
    return APIClient()


@pytest.fixture
def auth_client(client, user):
    """Authenticated client for the primary test user."""
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def pending_transaction(user):
    """A standard pending transaction ready for reconciliation."""
    return Transaction.objects.create(
        user=user,
        transaction_type=Transaction.TransactionType.STK_PUSH,
        amount='100.00',
        phone_number='254712345678',
        account_reference='INV-001',
        merchant_request_id='MR-001',
        checkout_request_id='ws_CO_test_001',
        status=Transaction.Status.REQUESTED,
        created_at=timezone.now() - timedelta(minutes=10),
    )


@pytest.fixture
def resolved_transaction(user):
    """A transaction that's already resolved (should not appear in pending).

    Sets reconciled_at so it appears in the reconciled list — required
    by the reconciliation view's `reconciled_at__isnull=False` filter.
    """
    return Transaction.objects.create(
        user=user,
        transaction_type=Transaction.TransactionType.STK_PUSH,
        amount='200.00',
        phone_number='254712345678',
        account_reference='INV-002',
        merchant_request_id='MR-002',
        checkout_request_id='ws_CO_resolved',
        receipt_number='NLE123ABC',
        status=Transaction.Status.SUCCESS,
        reconciled_at=timezone.now() - timedelta(minutes=5),
        created_at=timezone.now() - timedelta(minutes=30),
    )


@pytest.fixture
def transaction_no_checkout_request(user):
    """A transaction without a checkout_request_id (edge case)."""
    return Transaction.objects.create(
        user=user,
        transaction_type=Transaction.TransactionType.STK_PUSH,
        amount='50.00',
        phone_number='254712345678',
        account_reference='INV-003',
        merchant_request_id='MR-003',
        checkout_request_id='',
        status=Transaction.Status.PENDING,
        created_at=timezone.now() - timedelta(minutes=5),
    )


def mock_daraja_token():
    """Register a mock for the Daraja OAuth token endpoint."""
    responses.get(
        'https://sandbox.safaricom.co.ke/oauth/v1/generate'
        '?grant_type=client_credentials',
        json={'access_token': 'test_token_123', 'expires_in': '3599'},
        status=200,
    )


# =========================================================================
# Authentication
# =========================================================================

class TestReconciliationAuth:
    """Unauthenticated requests should be rejected."""

    def test_get_requires_auth(self, client):
        response = client.get('/api/payments/reconciliation/')
        assert response.status_code == 401

    def test_post_bulk_requires_auth(self, client):
        response = client.post('/api/payments/reconciliation/')
        assert response.status_code == 401

    def test_post_single_requires_auth(self, client):
        response = client.post(f'/api/payments/reconciliation/{uuid.uuid4()}/')
        assert response.status_code == 401


# =========================================================================
# GET — List Pending Transactions
# =========================================================================

class TestReconciliationList:
    """GET /api/payments/reconciliation/"""

    def test_returns_only_pending_transactions(self, auth_client, pending_transaction, resolved_transaction):
        """Only transactions with 'pending' or 'requested' status are returned."""
        response = auth_client.get('/api/payments/reconciliation/')

        assert response.status_code == 200
        data = response.json()
        assert data['pending']['count'] == 1
        assert data['pending']['results'][0]['id'] == str(pending_transaction.id)

    def test_excludes_resolved_transactions(self, auth_client, resolved_transaction):
        """Success/failed transactions should not appear pending list."""
        response = auth_client.get('/api/payments/reconciliation/')

        assert response.status_code == 200
        assert response.json()['pending']['count'] == 0

    def test_excludes_transactions_from_other_users(self, auth_client, user, other_user):
        """Users should only see their own pending transactions."""
        # Create a pending transaction for the other user
        Transaction.objects.create(
            user=other_user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='300.00',
            phone_number='254712345678',
            account_reference='OTHER-INV',
            checkout_request_id='ws_CO_other',
            status=Transaction.Status.REQUESTED,
        )

        response = auth_client.get('/api/payments/reconciliation/')

        assert response.status_code == 200
        assert response.json()['pending']['count'] == 0

    def test_returns_age_and_attempts(self, auth_client, pending_transaction):
        """Each result should include age_seconds and reconciliation_attempts."""
        response = auth_client.get('/api/payments/reconciliation/')

        assert response.status_code == 200
        result = response.json()['pending']['results'][0]
        assert 'age_seconds' in result
        assert result['age_seconds'] >= 0  # Can be 0 if created in the same second
        assert result['reconciliation_attempts'] == 0

    def test_returns_empty_lists_when_nothing(self, auth_client):
        """A user with no transactions gets empty pending + reconciled lists."""
        response = auth_client.get('/api/payments/reconciliation/')

        assert response.status_code == 200
        data = response.json()
        assert data['pending']['count'] == 0
        assert data['pending']['results'] == []
        assert data['reconciled'] == []

    def test_pending_status_values_included(self, auth_client, user):
        """Both 'pending' and 'requested' statuses should be returned."""
        pending_txn = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='150.00',
            phone_number='254712345678',
            checkout_request_id='ws_CO_pending',
            status=Transaction.Status.PENDING,
            created_at=timezone.now() - timedelta(minutes=3),
        )
        requested_txn = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='250.00',
            phone_number='254711223344',
            checkout_request_id='ws_CO_requested',
            status=Transaction.Status.REQUESTED,
            created_at=timezone.now() - timedelta(minutes=5),
        )

        response = auth_client.get('/api/payments/reconciliation/')

        assert response.status_code == 200
        ids = {r['id'] for r in response.json()['pending']['results']}
        assert str(pending_txn.id) in ids
        assert str(requested_txn.id) in ids
        assert response.json()['pending']['count'] == 2

    def test_reconciled_transactions_included(self, auth_client, resolved_transaction):
        """Recently reconciled transactions appear in the reconciled list."""
        response = auth_client.get('/api/payments/reconciliation/')

        assert response.status_code == 200
        data = response.json()
        assert len(data['reconciled']) == 1
        assert data['reconciled'][0]['id'] == str(resolved_transaction.id)
        assert data['reconciled'][0]['status'] == 'success'
        assert data['reconciled'][0]['receipt_number'] == 'NLE123ABC'

    def test_reconciled_has_no_unreconciled(self, auth_client, pending_transaction, resolved_transaction):
        """Pending transactions should not appear in reconciled list."""
        response = auth_client.get('/api/payments/reconciliation/')

        assert response.status_code == 200
        reconciled_ids = {r['id'] for r in response.json()['reconciled']}
        assert str(pending_transaction.id) not in reconciled_ids

    def test_excludes_b2c_transactions_from_pending_list(self, auth_client, user):
        """B2C transactions should not appear in the pending reconciliation list."""
        Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.B2C,
            amount='1000.00',
            phone_number='254712345678',
            account_reference='B2C-TEST',
            checkout_request_id='ws_CO_b2c',
            status=Transaction.Status.REQUESTED,
            created_at=timezone.now() - timedelta(minutes=10),
        )

        response = auth_client.get('/api/payments/reconciliation/')

        assert response.status_code == 200
        assert response.json()['pending']['count'] == 0

    def test_excludes_c2b_transactions_from_pending_list(self, auth_client, user):
        """C2B transactions should not appear in the pending reconciliation list."""
        Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.C2B,
            amount='500.00',
            phone_number='254712345678',
            account_reference='C2B-TEST',
            checkout_request_id='ws_CO_c2b',
            status=Transaction.Status.REQUESTED,
            created_at=timezone.now() - timedelta(minutes=10),
        )

        response = auth_client.get('/api/payments/reconciliation/')

        assert response.status_code == 200
        assert response.json()['pending']['count'] == 0

    def test_excludes_b2c_transactions_from_reconciled_list(self, auth_client, user):
        """B2C transactions should not appear in the reconciled list."""
        Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.B2C,
            amount='2000.00',
            phone_number='254712345678',
            account_reference='B2C-REC',
            checkout_request_id='ws_CO_b2c_rec',
            status=Transaction.Status.SUCCESS,
            reconciled_at=timezone.now() - timedelta(minutes=5),
        )

        response = auth_client.get('/api/payments/reconciliation/')

        assert response.status_code == 200
        assert len(response.json()['reconciled']) == 0

    def test_excludes_c2b_transactions_from_reconciled_list(self, auth_client, user):
        """C2B transactions should not appear in the reconciled list."""
        Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.C2B,
            amount='750.00',
            phone_number='254712345678',
            account_reference='C2B-REC',
            checkout_request_id='ws_CO_c2b_rec',
            status=Transaction.Status.SUCCESS,
            reconciled_at=timezone.now() - timedelta(minutes=3),
        )

        response = auth_client.get('/api/payments/reconciliation/')

        assert response.status_code == 200
        assert len(response.json()['reconciled']) == 0

    def test_reconciled_limited_to_10(self, auth_client, user):
        """At most 10 recently reconciled transactions are returned."""
        for i in range(15):
            Transaction.objects.create(
                user=user,
                transaction_type=Transaction.TransactionType.STK_PUSH,
                amount=f'{(i + 1) * 10}.00',
                phone_number='254712345678',
                account_reference=f'BULK-REC-{i}',
                checkout_request_id=f'ws_CO_rec_{i}',
                receipt_number=f'REC{i:04d}',
                status=Transaction.Status.SUCCESS if i % 2 == 0 else Transaction.Status.FAILED,
                reconciled_at=timezone.now() - timedelta(minutes=i),
            )

        response = auth_client.get('/api/payments/reconciliation/')

        assert response.status_code == 200
        assert len(response.json()['reconciled']) == 10


# =========================================================================
# POST — Reconcile Single Transaction
# =========================================================================

class TestReconcileSingle:
    """POST /api/payments/reconciliation/<pk>/"""

    @responses.activate
    def test_success_result_code_0(self, auth_client, pending_transaction):
        """ResultCode 0 marks the transaction as success and returns receipt."""
        mock_daraja_token()
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpushquery/v1/query',
            json={
                'ResponseCode': '0',
                'ResultCode': 0,
                'ResultDesc': 'The service request is processed successfully.',
                'MerchantRequestID': 'MR-001',
                'CheckoutRequestID': 'ws_CO_test_001',
                'Receipt': 'NLE71H7G87',
            },
            status=200,
        )

        url = f'/api/payments/reconciliation/{pending_transaction.id}/'
        response = auth_client.post(url)

        assert response.status_code == 200
        data = response.json()
        assert data['status'] == 'success'
        assert data['receipt_number'] == 'NLE71H7G87'
        assert data['result_code'] == '0'
        assert data['message'] == '✅ Payment confirmed!'
        assert data['reconciliation_attempts'] == 1

        # Verify the DB was updated
        txn = Transaction.objects.get(id=pending_transaction.id)
        assert txn.status == Transaction.Status.SUCCESS
        assert txn.receipt_number == 'NLE71H7G87'
        assert txn.reconciled_at is not None

    @responses.activate
    def test_timeout_result_code_1037(self, auth_client, pending_transaction):
        """ResultCode 1037 leaves the transaction as pending for future retry."""
        mock_daraja_token()
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpushquery/v1/query',
            json={
                'ResponseCode': '0',
                'ResultCode': 1037,
                'ResultDesc': 'DS timeout. The transaction did not complete in the allowed time',
                'CheckoutRequestID': 'ws_CO_test_001',
            },
            status=200,
        )

        url = f'/api/payments/reconciliation/{pending_transaction.id}/'
        response = auth_client.post(url)

        assert response.status_code == 200
        data = response.json()
        assert data['status'] == 'requested'  # Still pending
        assert data['receipt_number'] == ''
        assert data['result_code'] == '1037'
        assert 'retrying automatically' in data['message']
        assert data['reconciliation_attempts'] == 1

        # DB should still reflect requested status with incremented attempts
        txn = Transaction.objects.get(id=pending_transaction.id)
        assert txn.status == Transaction.Status.REQUESTED
        assert txn.reconciliation_attempts == 1

    @responses.activate
    def test_failure_other_result_code(self, auth_client, pending_transaction):
        """Non-zero, non-1037 ResultCode marks the transaction as failed."""
        mock_daraja_token()
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpushquery/v1/query',
            json={
                'ResponseCode': '0',
                'ResultCode': 1032,
                'ResultDesc': 'Request cancelled by user',
                'CheckoutRequestID': 'ws_CO_test_001',
            },
            status=200,
        )

        url = f'/api/payments/reconciliation/{pending_transaction.id}/'
        response = auth_client.post(url)

        assert response.status_code == 200
        data = response.json()
        assert data['status'] == 'failed'
        assert data['result_code'] == '1032'
        assert 'cancelled' in data['message']

        # DB should reflect failed status
        txn = Transaction.objects.get(id=pending_transaction.id)
        assert txn.status == Transaction.Status.FAILED
        assert txn.reconciled_at is not None

    @responses.activate
    def test_network_error_returns_502(self, auth_client, pending_transaction):
        """When the Daraja API returns an HTTP error, return a friendly 502."""
        mock_daraja_token()
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpushquery/v1/query',
            body='Service Unavailable',
            status=503,
        )

        url = f'/api/payments/reconciliation/{pending_transaction.id}/'
        response = auth_client.post(url)

        assert response.status_code == 502
        data = response.json()
        assert 'error' in data
        assert 'Daraja query failed' in data['error']

    @responses.activate
    def test_network_error_propagates_with_status_502(self, auth_client, pending_transaction):
        """A connectivity error (connection refused) should also return 502."""
        mock_daraja_token()
        from requests.exceptions import ConnectionError
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpushquery/v1/query',
            body=ConnectionError('Connection refused'),
        )

        url = f'/api/payments/reconciliation/{pending_transaction.id}/'
        response = auth_client.post(url)

        assert response.status_code == 502
        data = response.json()
        assert 'error' in data
        assert 'Connection refused' in data['error']

    def test_transaction_not_found_returns_404(self, auth_client):
        """Reconciling a non-existent transaction returns 404."""
        fake_id = uuid.uuid4()
        url = f'/api/payments/reconciliation/{fake_id}/'
        response = auth_client.post(url)

        assert response.status_code == 404
        assert 'not found' in response.json()['error'].lower()

    def test_transaction_no_checkout_id_returns_400(self, auth_client, transaction_no_checkout_request):
        """A transaction without checkout_request_id returns 400."""
        url = f'/api/payments/reconciliation/{transaction_no_checkout_request.id}/'
        response = auth_client.post(url)

        assert response.status_code == 400
        assert 'checkout_request_id' in response.json()['error'].lower()

    def test_other_users_transaction_returns_404(self, auth_client, other_user):
        """A user cannot reconcile another user's transaction."""
        other_txn = Transaction.objects.create(
            user=other_user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='500.00',
            phone_number='254712345678',
            account_reference='PRIVATE',
            checkout_request_id='ws_CO_private',
            status=Transaction.Status.REQUESTED,
        )

        url = f'/api/payments/reconciliation/{other_txn.id}/'
        response = auth_client.post(url)

        assert response.status_code == 404

    def test_already_resolved_returns_404(self, auth_client, resolved_transaction):
        """An already resolved transaction should not be reconcile-able."""
        url = f'/api/payments/reconciliation/{resolved_transaction.id}/'
        response = auth_client.post(url)

        assert response.status_code == 404
        assert 'already resolved' in response.json()['error'].lower()

    @responses.activate
    def test_result_code_0_with_multiple_receipt_fields(self, auth_client, user):
        """
        The response may have receipt in 'MpesaReceiptNumber' or 'MpesaReceipt'.
        The view checks multiple key names.
        """
        txn = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='999.00',
            phone_number='254712345678',
            account_reference='RECEIPT-TEST',
            checkout_request_id='ws_CO_receipt_test',
            status=Transaction.Status.REQUESTED,
        )
        mock_daraja_token()
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpushquery/v1/query',
            json={
                'ResponseCode': '0',
                'ResultCode': 0,
                'ResultDesc': 'Success',
                # No 'Receipt' field — only MpesaReceiptNumber
                'MpesaReceiptNumber': 'MPE123ABC',
            },
            status=200,
        )

        url = f'/api/payments/reconciliation/{txn.id}/'
        response = auth_client.post(url)

        assert response.status_code == 200
        assert response.json()['receipt_number'] == 'MPE123ABC'

    @responses.activate
    def test_success_triggers_webhook_delivery(self, auth_client, pending_transaction, monkeypatch):
        """When a transaction changes status, webhook delivery should be triggered."""
        triggered = []

        def fake_delay(txn_id):
            triggered.append(txn_id)

        import apps.payments.views as views_module
        monkeypatch.setattr(views_module.deliver_all_webhooks, 'delay', fake_delay)

        mock_daraja_token()
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpushquery/v1/query',
            json={'ResultCode': 0, 'ResultDesc': 'Success', 'Receipt': 'WEB123'},
            status=200,
        )

        url = f'/api/payments/reconciliation/{pending_transaction.id}/'
        auth_client.post(url)

        assert len(triggered) == 1
        assert str(pending_transaction.id) in triggered[0]

    @responses.activate
    def test_timeout_does_not_trigger_webhook(self, auth_client, pending_transaction, monkeypatch):
        """A 1037 timeout does not trigger webhooks (status didn't change)."""
        triggered = []

        def fake_delay(txn_id):
            triggered.append(txn_id)

        import apps.payments.views as views_module
        monkeypatch.setattr(views_module.deliver_all_webhooks, 'delay', fake_delay)

        mock_daraja_token()
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpushquery/v1/query',
            json={'ResultCode': 1037, 'ResultDesc': 'Timeout'},
            status=200,
        )

        url = f'/api/payments/reconciliation/{pending_transaction.id}/'
        auth_client.post(url)

        assert len(triggered) == 0

    @responses.activate
    def test_result_code_as_string(self, auth_client, pending_transaction):
        """ResultCode may come as a string '0' instead of integer 0."""
        mock_daraja_token()
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpushquery/v1/query',
            json={
                'ResponseCode': '0',
                'ResultCode': '0',
                'ResultDesc': 'Success',
                'Receipt': 'STR_RCPT',
            },
            status=200,
        )

        url = f'/api/payments/reconciliation/{pending_transaction.id}/'
        response = auth_client.post(url)

        assert response.status_code == 200
        assert response.json()['status'] == 'success'

    @responses.activate
    def test_failure_increments_attempts_in_db(self, auth_client, pending_transaction):
        """Even on failure, reconciliation_attempts should increment."""
        mock_daraja_token()
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpushquery/v1/query',
            json={'ResultCode': 1, 'ResultDesc': 'General failure'},
            status=200,
        )

        url = f'/api/payments/reconciliation/{pending_transaction.id}/'
        auth_client.post(url)

        txn = Transaction.objects.get(id=pending_transaction.id)
        assert txn.reconciliation_attempts == 1
        assert txn.reconciled_at is not None
        assert txn.status == Transaction.Status.FAILED


# =========================================================================
# POST — Reconcile All Pending (Bulk)
# =========================================================================

class TestReconcileAll:
    """POST /api/payments/reconciliation/"""

    def test_triggers_async_tasks(self, auth_client, user, monkeypatch):
        """Reconciling all pending transactions spawns Celery tasks."""
        # Create a few pending transactions
        for i in range(3):
            Transaction.objects.create(
                user=user,
                transaction_type=Transaction.TransactionType.STK_PUSH,
                amount=f'{(i + 1) * 100}.00',
                phone_number='254712345678',
                account_reference=f'BULK-{i}',
                checkout_request_id=f'ws_CO_bulk_{i}',
                status=Transaction.Status.REQUESTED,
                created_at=timezone.now() - timedelta(minutes=5 + i),
            )

        triggered = []

        def fake_delay(txn_id):
            triggered.append(txn_id)

        import apps.payments.views as views_module
        monkeypatch.setattr(views_module.reconcile_transaction_task, 'delay', fake_delay)

        response = auth_client.post('/api/payments/reconciliation/')

        assert response.status_code == 200
        data = response.json()
        assert data['count'] == 3
        assert 'Reconciliation triggered' in data['message']
        assert len(triggered) == 3

    def test_skips_transactions_without_checkout_id(self, auth_client, user):
        """Transactions without checkout_request_id should be excluded."""
        Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='100.00',
            phone_number='254712345678',
            account_reference='NO-CHECKOUT',
            checkout_request_id='',  # Empty
            status=Transaction.Status.REQUESTED,
        )

        response = auth_client.post('/api/payments/reconciliation/')

        assert response.status_code == 200
        assert response.json()['count'] == 0

    def test_returns_zero_when_nothing_pending(self, auth_client):
        """A user with no pending transactions gets count 0."""
        response = auth_client.post('/api/payments/reconciliation/')

        assert response.status_code == 200
        assert response.json()['count'] == 0

    def test_only_own_transactions(self, auth_client, user, other_user):
        """Bulk reconciliation should only affect the user's own transactions."""
        Transaction.objects.create(
            user=other_user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='999.00',
            phone_number='254712345678',
            account_reference='NOT-MINE',
            checkout_request_id='ws_CO_not_mine',
            status=Transaction.Status.REQUESTED,
        )

        response = auth_client.post('/api/payments/reconciliation/')

        assert response.status_code == 200
        assert response.json()['count'] == 0

    @responses.activate
    def test_excludes_b2c_from_bulk(self, auth_client, user, monkeypatch):
        """B2C transactions should be excluded from bulk reconciliation."""
        Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.B2C,
            amount='1000.00',
            phone_number='254712345678',
            account_reference='B2C-BULK',
            checkout_request_id='ws_CO_b2c_bulk',
            status=Transaction.Status.REQUESTED,
            created_at=timezone.now() - timedelta(minutes=10),
        )

        triggered = []
        import apps.payments.views as views_module
        monkeypatch.setattr(
            views_module.reconcile_transaction_task, 'delay',
            lambda tid: triggered.append(tid),
        )

        response = auth_client.post('/api/payments/reconciliation/')

        assert response.status_code == 200
        assert response.json()['count'] == 0
        assert len(triggered) == 0

    def test_excludes_c2b_from_bulk(self, auth_client, user, monkeypatch):
        """C2B transactions should be excluded from bulk reconciliation."""
        Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.C2B,
            amount='500.00',
            phone_number='254712345678',
            account_reference='C2B-BULK',
            checkout_request_id='ws_CO_c2b_bulk',
            status=Transaction.Status.REQUESTED,
            created_at=timezone.now() - timedelta(minutes=10),
        )

        triggered = []
        import apps.payments.views as views_module
        monkeypatch.setattr(
            views_module.reconcile_transaction_task, 'delay',
            lambda tid: triggered.append(tid),
        )

        response = auth_client.post('/api/payments/reconciliation/')

        assert response.status_code == 200
        assert response.json()['count'] == 0
        assert len(triggered) == 0

    def test_bulk_can_invoke_with_pending_and_resolved_mixed(self, auth_client, user, monkeypatch):
        """Only pending/requested transactions are included in bulk."""
        # Create mix of resolved and pending
        Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='100.00',
            phone_number='254712345678',
            account_reference='ALREADY-SUCCESS',
            checkout_request_id='ws_CO_done',
            status=Transaction.Status.SUCCESS,
        )
        Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='200.00',
            phone_number='254712345678',
            account_reference='SHOULD-BE-COUNTED',
            checkout_request_id='ws_CO_pending_bulk',
            status=Transaction.Status.REQUESTED,
        )

        triggered = []
        import apps.payments.views as views_module
        monkeypatch.setattr(views_module.reconcile_transaction_task, 'delay', lambda tid: triggered.append(tid))

        response = auth_client.post('/api/payments/reconciliation/')

        assert response.status_code == 200
        assert response.json()['count'] == 1
        assert len(triggered) == 1
