"""
Tests for the Celery reconcile_transaction task.

Covers all four code paths:
  - ResultCode 0   → success (atomic F() update, status change, receipt, webhook)
  - ResultCode 1037 → timeout (atomic F() increment, status unchanged, no webhook)
  - Other code     → failure (atomic F() update, status failed, webhook)
  - Network error  → atomic F() increment, no status change

Plus edge cases:
  - Transaction not found       → silent return
  - Already resolved            → silent return
  - No checkout_request_id      → silent return
"""

from datetime import timedelta

import pytest
import responses
from django.test.utils import override_settings
from django.utils import timezone

from apps.payments.models import Transaction
from unittest.mock import patch

from apps.payments.tasks import reconcile_transaction, reconcile_stale_transactions, send_reconciliation_notification

TEST_SETTINGS = override_settings(
    DARAJA_CONSUMER_KEY='test_consumer_key',
    DARAJA_CONSUMER_SECRET='test_consumer_secret',
    DARAJA_PASSKEY='test_passkey',
    DARAJA_SHORTCODE='174379',
    DARAJA_CALLBACK_URL='https://example.com/api/daraja/callback/',
    DARAJA_ENVIRONMENT='sandbox',
)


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
def pending_txn(user):
    """A pending STK Push transaction ready for reconciliation."""
    return Transaction.objects.create(
        user=user,
        transaction_type=Transaction.TransactionType.STK_PUSH,
        amount='100.00',
        phone_number='254712345678',
        account_reference='INV-001',
        merchant_request_id='MR-001',
        checkout_request_id='ws_CO_task_test',
        status=Transaction.Status.REQUESTED,
        reconciliation_attempts=0,
        created_at=timezone.now() - timedelta(minutes=10),
    )


@pytest.fixture
def resolved_txn(user):
    """An already-resolved transaction (should be skipped)."""
    return Transaction.objects.create(
        user=user,
        transaction_type=Transaction.TransactionType.STK_PUSH,
        amount='200.00',
        phone_number='254712345678',
        account_reference='DONE',
        checkout_request_id='ws_CO_done',
        receipt_number='NLE999',
        status=Transaction.Status.SUCCESS,
        created_at=timezone.now() - timedelta(hours=1),
    )


def mock_daraja_token():
    """Register a mock for the Daraja OAuth token endpoint."""
    responses.get(
        'https://sandbox.safaricom.co.ke/oauth/v1/generate'
        '?grant_type=client_credentials',
        json={'access_token': 'task_test_token', 'expires_in': '3599'},
        status=200,
    )


def mock_daraja_query(response_data, status=200):
    """Register a mock for the STK Push query endpoint."""
    responses.post(
        'https://sandbox.safaricom.co.ke/mpesa/stkpushquery/v1/query',
        json=response_data,
        status=status,
    )


# =========================================================================
# ResultCode 0 — Success
# =========================================================================

class TestReconcileSuccess:
    """ResultCode 0 → payment confirmed."""

    @responses.activate
    def test_success_updates_status_and_sets_receipt(self, pending_txn, monkeypatch):
        """On success, the transaction is marked complete with receipt."""
        mock_daraja_token()
        mock_daraja_query({
            'ResultCode': 0,
            'ResultDesc': 'The service request is processed successfully.',
            'Receipt': 'NLE71H7G87',
        })

        # Silence Celery task dispatches
        monkeypatch.setattr('apps.payments.tasks.deliver_all_webhooks.delay', lambda tid: None)
        monkeypatch.setattr('apps.payments.tasks.send_reconciliation_notification.delay', lambda tid: None)

        with TEST_SETTINGS:
            reconcile_transaction(str(pending_txn.id))

        pending_txn.refresh_from_db()
        assert pending_txn.status == Transaction.Status.SUCCESS
        assert pending_txn.receipt_number == 'NLE71H7G87'
        assert pending_txn.result_code == '0'
        assert pending_txn.reconciled_at is not None
        assert pending_txn.reconciliation_attempts == 1

    @responses.activate
    def test_success_without_receipt_field(self, pending_txn, monkeypatch):
        """Success works even when the response has no receipt field."""
        mock_daraja_token()
        mock_daraja_query({
            'ResultCode': 0,
            'ResultDesc': 'Success',
            # No receipt, no MpesaReceiptNumber
        })

        monkeypatch.setattr('apps.payments.tasks.deliver_all_webhooks.delay', lambda tid: None)
        monkeypatch.setattr('apps.payments.tasks.send_reconciliation_notification.delay', lambda tid: None)

        with TEST_SETTINGS:
            reconcile_transaction(str(pending_txn.id))

        pending_txn.refresh_from_db()
        assert pending_txn.status == Transaction.Status.SUCCESS
        assert pending_txn.receipt_number == ''

    @responses.activate
    def test_success_uses_atomic_f_update(self, pending_txn, monkeypatch):
        """The update uses atomic F() to prevent race conditions."""
        mock_daraja_token()
        mock_daraja_query({
            'ResultCode': 0,
            'ResultDesc': 'Success',
            'Receipt': 'ATO123',
        })

        monkeypatch.setattr('apps.payments.tasks.deliver_all_webhooks.delay', lambda tid: None)
        monkeypatch.setattr('apps.payments.tasks.send_reconciliation_notification.delay', lambda tid: None)

        original_attempts = pending_txn.reconciliation_attempts

        with TEST_SETTINGS:
            reconcile_transaction(str(pending_txn.id))

        pending_txn.refresh_from_db()
        # The F() increment should add 1 to the DB value
        assert pending_txn.reconciliation_attempts == original_attempts + 1

    @responses.activate
    def test_success_fires_webhooks_and_notifications(self, pending_txn, monkeypatch):
        """Deliver webhooks and notifications are triggered on success."""
        triggered_webhooks = []
        triggered_notifications = []

        monkeypatch.setattr(
            'apps.payments.tasks.deliver_all_webhooks.delay',
            lambda tid: triggered_webhooks.append(tid),
        )
        monkeypatch.setattr(
            'apps.payments.tasks.send_reconciliation_notification.delay',
            lambda tid: triggered_notifications.append(tid),
        )

        mock_daraja_token()
        mock_daraja_query({'ResultCode': 0, 'ResultDesc': 'Success', 'Receipt': 'WHK123'})

        with TEST_SETTINGS:
            reconcile_transaction(str(pending_txn.id))

        assert len(triggered_webhooks) == 1
        assert str(pending_txn.id) in triggered_webhooks[0]
        assert len(triggered_notifications) == 1
        assert str(pending_txn.id) in triggered_notifications[0]

    @responses.activate
    def test_success_handles_result_code_as_string(self, pending_txn, monkeypatch):
        """ResultCode may arrive as the string '0' from Daraja."""
        mock_daraja_token()
        mock_daraja_query({
            'ResultCode': '0',  # string, not int
            'ResultDesc': 'Success',
            'Receipt': 'STR_RCPT',
        })

        monkeypatch.setattr('apps.payments.tasks.deliver_all_webhooks.delay', lambda tid: None)
        monkeypatch.setattr('apps.payments.tasks.send_reconciliation_notification.delay', lambda tid: None)

        with TEST_SETTINGS:
            reconcile_transaction(str(pending_txn.id))

        pending_txn.refresh_from_db()
        assert pending_txn.status == Transaction.Status.SUCCESS


# =========================================================================
# ResultCode 1037 — Timeout
# =========================================================================

class TestReconcileTimeout:
    """ResultCode 1037 → Daraja timeout — retry next cycle."""

    @responses.activate
    def test_timeout_increments_attempts_only(self, pending_txn, monkeypatch):
        """1037 increments attempts but does NOT change terminal status."""
        mock_daraja_token()
        mock_daraja_query({
            'ResultCode': 1037,
            'ResultDesc': 'DS timeout. Transaction did not complete in the allowed time',
        })

        monkeypatch.setattr('apps.payments.tasks.deliver_all_webhooks.delay', lambda tid: None)
        monkeypatch.setattr('apps.payments.tasks.send_reconciliation_notification.delay', lambda tid: None)

        with TEST_SETTINGS:
            reconcile_transaction(str(pending_txn.id))

        pending_txn.refresh_from_db()
        assert pending_txn.status == Transaction.Status.REQUESTED  # Unchanged
        assert pending_txn.reconciled_at is None  # Not marked as reconciled
        assert pending_txn.reconciliation_attempts == 1
        assert pending_txn.result_code == '1037'
        assert 'timeout' in pending_txn.result_desc.lower()

    @responses.activate
    def test_timeout_does_not_fire_webhooks(self, pending_txn, monkeypatch):
        """No webhooks or notifications on timeout (status didn't change)."""
        triggered_webhooks = []
        triggered_notifications = []

        monkeypatch.setattr(
            'apps.payments.tasks.deliver_all_webhooks.delay',
            lambda tid: triggered_webhooks.append(tid),
        )
        monkeypatch.setattr(
            'apps.payments.tasks.send_reconciliation_notification.delay',
            lambda tid: triggered_notifications.append(tid),
        )

        mock_daraja_token()
        mock_daraja_query({'ResultCode': 1037, 'ResultDesc': 'Timeout'})

        with TEST_SETTINGS:
            reconcile_transaction(str(pending_txn.id))

        assert len(triggered_webhooks) == 0
        assert len(triggered_notifications) == 0


# =========================================================================
# Other ResultCode — Terminal Failure
# =========================================================================

class TestReconcileFailure:
    """Non-zero, non-1037 ResultCode → terminal failure."""

    @responses.activate
    def test_failure_updates_status_and_reconciled_at(self, pending_txn, monkeypatch):
        """A failure result code marks the transaction as failed."""
        mock_daraja_token()
        mock_daraja_query({
            'ResultCode': 1032,
            'ResultDesc': 'Request cancelled by user',
        })

        monkeypatch.setattr('apps.payments.tasks.deliver_all_webhooks.delay', lambda tid: None)
        monkeypatch.setattr('apps.payments.tasks.send_reconciliation_notification.delay', lambda tid: None)

        with TEST_SETTINGS:
            reconcile_transaction(str(pending_txn.id))

        pending_txn.refresh_from_db()
        assert pending_txn.status == Transaction.Status.FAILED
        assert pending_txn.result_code == '1032'
        assert 'cancelled' in pending_txn.result_desc.lower()
        assert pending_txn.reconciled_at is not None
        assert pending_txn.reconciliation_attempts == 1

    @responses.activate
    def test_failure_fires_webhooks(self, pending_txn, monkeypatch):
        """Webhooks and notifications fire on terminal failure."""
        triggered_webhooks = []
        triggered_notifications = []

        monkeypatch.setattr(
            'apps.payments.tasks.deliver_all_webhooks.delay',
            lambda tid: triggered_webhooks.append(tid),
        )
        monkeypatch.setattr(
            'apps.payments.tasks.send_reconciliation_notification.delay',
            lambda tid: triggered_notifications.append(tid),
        )

        mock_daraja_token()
        mock_daraja_query({'ResultCode': 1, 'ResultDesc': 'General failure'})

        with TEST_SETTINGS:
            reconcile_transaction(str(pending_txn.id))

        assert len(triggered_webhooks) == 1
        assert len(triggered_notifications) == 1


# =========================================================================
# Network Error
# =========================================================================

class TestReconcileNetworkError:
    """Network/timeout errors → atomic F() increment, no status change."""

    @responses.activate
    def test_network_error_increments_attempts(self, pending_txn, monkeypatch):
        """When Daraja is unreachable, attempts increment atomically."""
        mock_daraja_token()
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpushquery/v1/query',
            body='Service Unavailable',
            status=503,
        )

        monkeypatch.setattr('apps.payments.tasks.deliver_all_webhooks.delay', lambda tid: None)
        monkeypatch.setattr('apps.payments.tasks.send_reconciliation_notification.delay', lambda tid: None)

        with TEST_SETTINGS:
            reconcile_transaction(str(pending_txn.id))

        pending_txn.refresh_from_db()
        assert pending_txn.status == Transaction.Status.REQUESTED  # Unchanged
        assert pending_txn.reconciled_at is None
        assert pending_txn.reconciliation_attempts == 1

    @responses.activate
    def test_connection_error_increments_attempts(self, pending_txn, monkeypatch):
        """A connection refused error also increments attempts atomically."""
        from requests.exceptions import ConnectionError
        mock_daraja_token()
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpushquery/v1/query',
            body=ConnectionError('Connection refused'),
        )

        monkeypatch.setattr('apps.payments.tasks.deliver_all_webhooks.delay', lambda tid: None)
        monkeypatch.setattr('apps.payments.tasks.send_reconciliation_notification.delay', lambda tid: None)

        with TEST_SETTINGS:
            reconcile_transaction(str(pending_txn.id))

        pending_txn.refresh_from_db()
        assert pending_txn.reconciliation_attempts == 1
        assert pending_txn.status == Transaction.Status.REQUESTED

    @responses.activate
    def test_network_error_uses_f_update(self, pending_txn, monkeypatch):
        """Network error path uses atomic F() to avoid TOCTOU races."""
        mock_daraja_token()
        responses.post(
            'https://sandbox.safaricom.co.ke/mpesa/stkpushquery/v1/query',
            body='Gateway Timeout',
            status=504,
        )

        monkeypatch.setattr('apps.payments.tasks.deliver_all_webhooks.delay', lambda tid: None)
        monkeypatch.setattr('apps.payments.tasks.send_reconciliation_notification.delay', lambda tid: None)

        original_attempts = pending_txn.reconciliation_attempts

        with TEST_SETTINGS:
            reconcile_transaction(str(pending_txn.id))

        pending_txn.refresh_from_db()
        # Verify the F() increment happened by checking the DB value
        assert pending_txn.reconciliation_attempts == original_attempts + 1


# =========================================================================
# Edge Cases
# =========================================================================

class TestReconcileEdgeCases:

    def test_transaction_not_found(self, db):
        """A non-existent transaction ID returns silently."""
        result = reconcile_transaction('00000000-0000-0000-0000-000000000000')
        assert result is None

    def test_already_resolved_skipped(self, resolved_txn):
        """An already-resolved transaction is skipped (early return before Daraja call)."""
        original_status = resolved_txn.status

        reconcile_transaction(str(resolved_txn.id))

        resolved_txn.refresh_from_db()
        assert resolved_txn.status == original_status  # No change
        assert resolved_txn.reconciliation_attempts == 0

    def test_no_checkout_request_id_skipped(self, user):
        """A transaction without checkout_request_id is skipped (early return)."""
        txn = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='50.00',
            phone_number='254712345678',
            account_reference='NO-CO',
            checkout_request_id='',  # Empty — the check is for truthiness
            status=Transaction.Status.REQUESTED,
        )

        reconcile_transaction(str(txn.id))

        txn.refresh_from_db()
        assert txn.status == Transaction.Status.REQUESTED
        assert txn.reconciliation_attempts == 0

    def test_failed_status_skipped(self, user):
        """Celery task skips 'failed' transactions (only re-checks pending/requested).
        The dashboard view allows re-checking failed transactions, but the
        Celery Beat task explicitly does not — this is by design."""
        txn = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='75.00',
            phone_number='254712345678',
            account_reference='FAIL-SKIP',
            checkout_request_id='ws_CO_fail_skip',
            status=Transaction.Status.FAILED,
        )

        reconcile_transaction(str(txn.id))

        txn.refresh_from_db()
        assert txn.status == Transaction.Status.FAILED  # Unchanged
        assert txn.reconciliation_attempts == 0

    @responses.activate
    def test_status_pending_is_accepted(self, user, monkeypatch):
        """Transactions with 'pending' status should also be reconciled."""
        txn = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='300.00',
            phone_number='254712345678',
            account_reference='PEND',
            checkout_request_id='ws_CO_pend',
            status=Transaction.Status.PENDING,
        )

        mock_daraja_token()
        mock_daraja_query({'ResultCode': 0, 'ResultDesc': 'Success', 'Receipt': 'PEND123'})

        monkeypatch.setattr('apps.payments.tasks.deliver_all_webhooks.delay', lambda tid: None)
        monkeypatch.setattr('apps.payments.tasks.send_reconciliation_notification.delay', lambda tid: None)

        with TEST_SETTINGS:
            reconcile_transaction(str(txn.id))

        txn.refresh_from_db()
        assert txn.status == Transaction.Status.SUCCESS

    @responses.activate
    def test_unknown_result_code_treated_as_failure(self, pending_txn, monkeypatch):
        """An unrecognized ResultCode is treated as a terminal failure."""
        mock_daraja_token()
        mock_daraja_query({
            'ResultCode': 9999,
            'ResultDesc': 'Something unexpected',
        })

        monkeypatch.setattr('apps.payments.tasks.deliver_all_webhooks.delay', lambda tid: None)
        monkeypatch.setattr('apps.payments.tasks.send_reconciliation_notification.delay', lambda tid: None)

        with TEST_SETTINGS:
            reconcile_transaction(str(pending_txn.id))

        pending_txn.refresh_from_db()
        assert pending_txn.status == Transaction.Status.FAILED
        assert pending_txn.result_code == '9999'


# =========================================================================
# Reconciliation Notification (send_reconciliation_notification)
# =========================================================================

class TestReconciliationNotification:
    """send_reconciliation_notification task — email content and delivery."""

    # ── Success notification ──

    @patch('apps.payments.tasks.send_mail')
    def test_success_sends_email_with_receipt(self, mock_send_mail, user):
        """A successful transaction sends email with receipt and success subject."""
        txn = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='100.00',
            phone_number='254712345678',
            account_reference='INV-001',
            receipt_number='NLE71H7G87',
            status=Transaction.Status.SUCCESS,
        )

        send_reconciliation_notification(str(txn.id))

        mock_send_mail.assert_called_once()
        args, kwargs = mock_send_mail.call_args
        assert kwargs['subject'] == '✅ Payment Received — Lipia Online'
        assert kwargs['recipient_list'] == ['test@example.com']
        assert 'NLE71H7G87' in kwargs['message']
        assert '✅ Success' in kwargs['message']
        assert 'KES 100.00' in kwargs['message']
        assert 'INV-001' in kwargs['message']
        assert kwargs['fail_silently'] is True

    @patch('apps.payments.tasks.send_mail')
    def test_success_email_contains_dashboard_link(self, mock_send_mail, user):
        """The email includes a link to the dashboard."""
        txn = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='50.00',
            phone_number='254712345678',
            account_reference='DASH',
            status=Transaction.Status.SUCCESS,
        )

        send_reconciliation_notification(str(txn.id))

        _, kwargs = mock_send_mail.call_args
        assert 'http://localhost:3000/dashboard/' in kwargs['message']

    @patch('apps.payments.tasks.send_mail')
    def test_success_without_receipt_omits_receipt_line(self, mock_send_mail, user):
        """A success without a receipt number omits the receipt line."""
        txn = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='200.00',
            phone_number='254712345678',
            account_reference='NO-RCPT',
            status=Transaction.Status.SUCCESS,
            receipt_number='',
        )

        send_reconciliation_notification(str(txn.id))

        _, kwargs = mock_send_mail.call_args
        message = kwargs['message']
        assert 'Receipt Number:' not in message
        assert '✅ Success' in message

    # ── Reconciled timestamp ──

    @patch('apps.payments.tasks.send_mail')
    @patch('django.utils.timezone.now')
    def test_reconciled_timestamp_in_success_email(self, mock_now, mock_send_mail, user):
        """The email body contains the 'Reconciled:' timestamp line with frozen time."""
        from datetime import datetime

        frozen_dt = datetime(2026, 6, 7, 14, 30, 0)
        mock_now.return_value = frozen_dt

        txn = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='100.00',
            phone_number='254712345678',
            account_reference='TS',
            receipt_number='TSTAMP123',
            status=Transaction.Status.SUCCESS,
        )

        send_reconciliation_notification(str(txn.id))

        _, kwargs = mock_send_mail.call_args
        message = kwargs['message']
        assert 'Reconciled: 2026-06-07 14:30:00' in message, \
            f'Expected timestamp line, got:\n{message}'

    @patch('apps.payments.tasks.send_mail')
    @patch('django.utils.timezone.now')
    def test_reconciled_timestamp_in_failure_email(self, mock_now, mock_send_mail, user):
        """Failure email also includes the reconciled timestamp with frozen time."""
        from datetime import datetime

        frozen_dt = datetime(2026, 6, 7, 8, 15, 45)
        mock_now.return_value = frozen_dt

        txn = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='250.00',
            phone_number='254712345678',
            account_reference='FAIL-TS',
            result_code='1032',
            result_desc='Cancelled',
            status=Transaction.Status.FAILED,
        )

        send_reconciliation_notification(str(txn.id))

        _, kwargs = mock_send_mail.call_args
        message = kwargs['message']
        assert 'Reconciled: 2026-06-07 08:15:45' in message, \
            f'Expected timestamp line, got:\n{message}'

    # ── Failure notification ──

    @patch('apps.payments.tasks.send_mail')
    def test_failure_sends_email_without_receipt(self, mock_send_mail, user):
        """A failed transaction sends email with failure subject, no receipt."""
        txn = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='300.00',
            phone_number='254712345678',
            account_reference='INV-002',
            result_code='1032',
            result_desc='Request cancelled by user',
            status=Transaction.Status.FAILED,
        )

        send_reconciliation_notification(str(txn.id))

        mock_send_mail.assert_called_once()
        _, kwargs = mock_send_mail.call_args
        assert kwargs['subject'] == '❌ Payment Failed — Lipia Online'
        assert kwargs['recipient_list'] == ['test@example.com']
        assert '❌ Failed' in kwargs['message']
        assert 'Receipt Number:' not in kwargs['message']
        assert 'KES 300.00' in kwargs['message']
        assert kwargs['fail_silently'] is True

    # ── Edge cases ──

    def test_transaction_not_found(self, db):
        """A non-existent transaction ID returns silently, no email sent."""
        result = send_reconciliation_notification(
            '00000000-0000-0000-0000-000000000000'
        )
        assert result is None

    @patch('apps.payments.tasks.send_mail')
    def test_user_without_email_skipped(self, mock_send_mail, django_user_model):
        """A user with no email address gets no notification."""
        user = django_user_model.objects.create_user(
            username='noemail',
            email='',  # Empty email
            password='testpass',
        )
        txn = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='400.00',
            phone_number='254712345678',
            account_reference='NO-EMAIL',
            status=Transaction.Status.SUCCESS,
        )

        send_reconciliation_notification(str(txn.id))

        mock_send_mail.assert_not_called()

    @patch('apps.payments.tasks.send_mail')
    def test_username_fallback(self, mock_send_mail, django_user_model):
        """A user without username gets addressed as 'there'."""
        user = django_user_model.objects.create_user(
            username='anon_user',
            email='anon@example.com',
            password='testpass',
        )
        # Set username to empty string directly (bypasses create_user validation)
        user.username = ''
        user.save(update_fields=['username'])

        txn = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='500.00',
            phone_number='254712345678',
            account_reference='ANON',
            status=Transaction.Status.SUCCESS,
        )

        send_reconciliation_notification(str(txn.id))

        _, kwargs = mock_send_mail.call_args
        assert 'Hi there,' in kwargs['message']

    @patch('apps.payments.tasks.send_mail')
    def test_site_url_override(self, mock_send_mail, user):
        """The SITE_URL setting is used for the dashboard link."""
        txn = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='600.00',
            phone_number='254712345678',
            account_reference='SITEURL',
            status=Transaction.Status.SUCCESS,
        )

        with override_settings(SITE_URL='https://mydomain.com'):
            send_reconciliation_notification(str(txn.id))

        _, kwargs = mock_send_mail.call_args
        assert 'https://mydomain.com/dashboard/' in kwargs['message']

    @patch('apps.payments.tasks.send_mail')
    def test_send_mail_called_with_from_email(self, mock_send_mail, user):
        """The email uses DEFAULT_FROM_EMAIL from settings."""
        txn = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='700.00',
            phone_number='254712345678',
            account_reference='FROM',
            status=Transaction.Status.SUCCESS,
        )

        with override_settings(DEFAULT_FROM_EMAIL='notifications@lipia.com'):
            send_reconciliation_notification(str(txn.id))

        _, kwargs = mock_send_mail.call_args
        assert kwargs['from_email'] == 'notifications@lipia.com'


# =========================================================================
# Reconcile Stale Transactions (Beat Task) — Query Filters
# =========================================================================

class TestReconcileStaleTransactions:
    """reconcile_stale_transactions — verifies the query filter logic."""

    def test_excludes_b2c_transactions(self, user):
        """B2C transactions are excluded even if they match other filters."""
        Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.B2C,
            amount='1000.00',
            phone_number='254712345678',
            account_reference='B2C-STALE',
            checkout_request_id='ws_CO_b2c_stale',
            status=Transaction.Status.REQUESTED,
            reconciliation_attempts=0,
            created_at=timezone.now() - timedelta(minutes=30),
        )

        with override_settings(
            RECONCILIATION_GRACE_PERIOD_MINUTES=0,
            RECONCILIATION_MAX_ATTEMPTS=10,
        ):
            result = reconcile_stale_transactions()

        assert '0 stale' in result, f'Expected 0, got: {result}'

    def test_excludes_c2b_transactions(self, user):
        """C2B transactions are excluded even if they match other filters."""
        Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.C2B,
            amount='500.00',
            phone_number='254712345678',
            account_reference='C2B-STALE',
            checkout_request_id='ws_CO_c2b_stale',
            status=Transaction.Status.REQUESTED,
            reconciliation_attempts=0,
            created_at=timezone.now() - timedelta(minutes=30),
        )

        with override_settings(
            RECONCILIATION_GRACE_PERIOD_MINUTES=0,
            RECONCILIATION_MAX_ATTEMPTS=10,
        ):
            result = reconcile_stale_transactions()

        assert '0 stale' in result, f'Expected 0, got: {result}'

    def test_includes_stk_push_transactions(self, user):
        """STK_PUSH transactions are included (positive control)."""
        Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='100.00',
            phone_number='254712345678',
            account_reference='STK-STALE',
            checkout_request_id='ws_CO_stk_stale',
            status=Transaction.Status.REQUESTED,
            reconciliation_attempts=0,
            created_at=timezone.now() - timedelta(minutes=30),
        )

        with override_settings(
            RECONCILIATION_GRACE_PERIOD_MINUTES=0,
            RECONCILIATION_MAX_ATTEMPTS=10,
        ):
            result = reconcile_stale_transactions()

        assert '1 stale' in result, f'Expected 1, got: {result}'

    def test_skips_transactions_at_max_attempts(self, user):
        """Transactions with attempts == RECONCILIATION_MAX_ATTEMPTS are skipped."""
        txn_at_max = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='100.00',
            phone_number='254712345678',
            account_reference='AT-MAX',
            checkout_request_id='ws_CO_at_max',
            status=Transaction.Status.REQUESTED,
            reconciliation_attempts=10,
            created_at=timezone.now() - timedelta(minutes=30),
        )

        with override_settings(
            RECONCILIATION_GRACE_PERIOD_MINUTES=0,
            RECONCILIATION_MAX_ATTEMPTS=10,
        ):
            result = reconcile_stale_transactions()

        assert '0 stale' in result, f'Expected 0, got: {result}'
        txn_at_max.refresh_from_db()
        assert txn_at_max.status == Transaction.Status.REQUESTED  # Unchanged
        assert txn_at_max.reconciliation_attempts == 10

    def test_includes_transactions_below_max_attempts(self, user):
        """Transactions with attempts < RECONCILIATION_MAX_ATTEMPTS are included."""
        Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='200.00',
            phone_number='254712345678',
            account_reference='BELOW-MAX',
            checkout_request_id='ws_CO_below_max',
            status=Transaction.Status.REQUESTED,
            reconciliation_attempts=9,
            created_at=timezone.now() - timedelta(minutes=30),
        )

        with override_settings(
            RECONCILIATION_GRACE_PERIOD_MINUTES=0,
            RECONCILIATION_MAX_ATTEMPTS=10,
        ):
            result = reconcile_stale_transactions()

        assert '1 stale' in result, f'Expected 1, got: {result}'

    def test_skips_transactions_above_max_attempts(self, user):
        """Transactions with attempts > RECONCILIATION_MAX_ATTEMPTS are skipped."""
        Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='300.00',
            phone_number='254712345678',
            account_reference='OVER-MAX',
            checkout_request_id='ws_CO_over_max',
            status=Transaction.Status.REQUESTED,
            reconciliation_attempts=15,
            created_at=timezone.now() - timedelta(minutes=30),
        )

        with override_settings(
            RECONCILIATION_GRACE_PERIOD_MINUTES=0,
            RECONCILIATION_MAX_ATTEMPTS=10,
        ):
            result = reconcile_stale_transactions()

        assert '0 stale' in result, f'Expected 0, got: {result}'

    def test_respects_grace_period(self, user):
        """Transactions newer than the grace period are not reconciled."""
        Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='400.00',
            phone_number='254712345678',
            account_reference='TOO-FRESH',
            checkout_request_id='ws_CO_fresh',
            status=Transaction.Status.REQUESTED,
            reconciliation_attempts=0,
            created_at=timezone.now(),  # Brand new, within grace period
        )

        with override_settings(
            RECONCILIATION_GRACE_PERIOD_MINUTES=10,  # 10 min grace
            RECONCILIATION_MAX_ATTEMPTS=10,
        ):
            result = reconcile_stale_transactions()

        assert '0 stale' in result, f'Expected 0, got: {result}'

    def test_respects_custom_max_attempts_from_settings(self, user):
        """The max_attempts threshold is read from settings."""
        Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='500.00',
            phone_number='254712345678',
            account_reference='CUSTOM-MAX',
            checkout_request_id='ws_CO_custom',
            status=Transaction.Status.REQUESTED,
            reconciliation_attempts=3,
            created_at=timezone.now() - timedelta(minutes=30),
        )

        with override_settings(
            RECONCILIATION_GRACE_PERIOD_MINUTES=0,
            RECONCILIATION_MAX_ATTEMPTS=3,  # 3 max — transaction has 3, so skipped
        ):
            result = reconcile_stale_transactions()

        assert '0 stale' in result, f'Expected 0, got: {result}'

    def test_excludes_success_transactions(self, user):
        """Resolved transactions are excluded even if below max attempts."""
        Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='600.00',
            phone_number='254712345678',
            account_reference='ALREADY-DONE',
            checkout_request_id='ws_CO_done_2',
            status=Transaction.Status.SUCCESS,
            reconciliation_attempts=0,
            created_at=timezone.now() - timedelta(minutes=30),
        )

        with override_settings(
            RECONCILIATION_GRACE_PERIOD_MINUTES=0,
            RECONCILIATION_MAX_ATTEMPTS=10,
        ):
            result = reconcile_stale_transactions()

        assert '0 stale' in result, f'Expected 0, got: {result}'

    def test_respects_batch_limit(self, user, monkeypatch):
        """Only RECONCILIATION_BATCH_SIZE transactions are dispatched per cycle."""
        # Create 5 stale transactions
        for i in range(5):
            Transaction.objects.create(
                user=user,
                transaction_type=Transaction.TransactionType.STK_PUSH,
                amount=f'{(i + 1) * 100}.00',
                phone_number='254712345678',
                account_reference=f'BATCH-{i}',
                checkout_request_id=f'ws_CO_batch_{i}',
                status=Transaction.Status.REQUESTED,
                reconciliation_attempts=0,
                created_at=timezone.now() - timedelta(minutes=30 + i),
            )

        dispatched = []
        monkeypatch.setattr(
            'apps.payments.tasks.reconcile_transaction.delay',
            lambda tid: dispatched.append(tid),
        )

        with override_settings(
            RECONCILIATION_GRACE_PERIOD_MINUTES=0,
            RECONCILIATION_MAX_ATTEMPTS=10,
            RECONCILIATION_BATCH_SIZE=2,  # Cap at 2
        ):
            result = reconcile_stale_transactions()

        # Only 2 should be dispatched despite 5 being eligible
        assert '2 stale' in result, f'Expected 2, got: {result}'
        assert len(dispatched) == 2

    def test_batch_limit_equal_to_total(self, user, monkeypatch):
        """When batch size == total eligible, all are dispatched."""
        for i in range(3):
            Transaction.objects.create(
                user=user,
                transaction_type=Transaction.TransactionType.STK_PUSH,
                amount=f'{(i + 1) * 100}.00',
                phone_number='254712345678',
                account_reference=f'EQUAL-{i}',
                checkout_request_id=f'ws_CO_eq_{i}',
                status=Transaction.Status.REQUESTED,
                reconciliation_attempts=0,
                created_at=timezone.now() - timedelta(minutes=30),
            )

        dispatched = []
        monkeypatch.setattr(
            'apps.payments.tasks.reconcile_transaction.delay',
            lambda tid: dispatched.append(tid),
        )

        with override_settings(
            RECONCILIATION_GRACE_PERIOD_MINUTES=0,
            RECONCILIATION_MAX_ATTEMPTS=10,
            RECONCILIATION_BATCH_SIZE=3,
        ):
            result = reconcile_stale_transactions()

        assert '3 stale' in result
        assert len(dispatched) == 3

    def test_default_batch_size_used_when_not_set(self, user, monkeypatch):
        """The default batch size of 200 is used when setting is not overridden."""
        for i in range(5):
            Transaction.objects.create(
                user=user,
                transaction_type=Transaction.TransactionType.STK_PUSH,
                amount=f'{(i + 1) * 100}.00',
                phone_number='254712345678',
                account_reference=f'DEFAULT-{i}',
                checkout_request_id=f'ws_CO_def_{i}',
                status=Transaction.Status.REQUESTED,
                reconciliation_attempts=0,
                created_at=timezone.now() - timedelta(minutes=30),
            )

        dispatched = []
        monkeypatch.setattr(
            'apps.payments.tasks.reconcile_transaction.delay',
            lambda tid: dispatched.append(tid),
        )

        # No RECONCILIATION_BATCH_SIZE override → defaults to 200
        with override_settings(
            RECONCILIATION_GRACE_PERIOD_MINUTES=0,
            RECONCILIATION_MAX_ATTEMPTS=10,
        ):
            result = reconcile_stale_transactions()

        assert '5 stale' in result
        assert len(dispatched) == 5

    def test_dispatches_correct_transaction_ids(self, user, monkeypatch):
        """Each dispatched task receives the correct transaction ID."""
        txn1 = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='100.00',
            phone_number='254712345678',
            account_reference='DISP-1',
            checkout_request_id='ws_CO_disp_1',
            status=Transaction.Status.REQUESTED,
            reconciliation_attempts=0,
            created_at=timezone.now() - timedelta(minutes=30),
        )
        txn2 = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='200.00',
            phone_number='254712345678',
            account_reference='DISP-2',
            checkout_request_id='ws_CO_disp_2',
            status=Transaction.Status.REQUESTED,
            reconciliation_attempts=0,
            created_at=timezone.now() - timedelta(minutes=25),
        )

        dispatched = []
        monkeypatch.setattr(
            'apps.payments.tasks.reconcile_transaction.delay',
            lambda tid: dispatched.append(tid),
        )

        with override_settings(
            RECONCILIATION_GRACE_PERIOD_MINUTES=0,
            RECONCILIATION_MAX_ATTEMPTS=10,
        ):
            reconcile_stale_transactions()

        assert len(dispatched) == 2
        assert str(txn1.id) in dispatched
        assert str(txn2.id) in dispatched

    def test_includes_transactions_from_multiple_users(self, user, django_user_model, monkeypatch):
        """Transactions from ALL users are included (no user filter in Beat task)."""
        # Create another user
        user_b = django_user_model.objects.create_user(
            username='otheruser',
            email='other@example.com',
            password='testpass',
        )

        # Create stale transactions for both users
        txn_a = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='100.00',
            phone_number='254712345678',
            account_reference='USER-A',
            checkout_request_id='ws_CO_ua',
            status=Transaction.Status.REQUESTED,
            reconciliation_attempts=0,
            created_at=timezone.now() - timedelta(minutes=30),
        )
        txn_b = Transaction.objects.create(
            user=user_b,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='200.00',
            phone_number='254798765432',
            account_reference='USER-B',
            checkout_request_id='ws_CO_ub',
            status=Transaction.Status.REQUESTED,
            reconciliation_attempts=0,
            created_at=timezone.now() - timedelta(minutes=25),
        )

        dispatched = []
        monkeypatch.setattr(
            'apps.payments.tasks.reconcile_transaction.delay',
            lambda tid: dispatched.append(tid),
        )

        with override_settings(
            RECONCILIATION_GRACE_PERIOD_MINUTES=0,
            RECONCILIATION_MAX_ATTEMPTS=10,
        ):
            result = reconcile_stale_transactions()

        assert '2 stale' in result, f'Expected 2, got: {result}'
        assert len(dispatched) == 2
        assert str(txn_a.id) in dispatched
        assert str(txn_b.id) in dispatched

    def test_excludes_disabled_user_transactions(self, user, django_user_model, monkeypatch):
        """Transactions belonging to disabled users (is_active=False) are excluded."""
        disabled_user = django_user_model.objects.create_user(
            username='disabled',
            email='disabled@example.com',
            password='testpass',
            is_active=False,
        )

        # Stale transaction for an active user → should be dispatched
        txn_active = Transaction.objects.create(
            user=user,  # Active by default
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='100.00',
            phone_number='254712345678',
            account_reference='ACTIVE',
            checkout_request_id='ws_CO_active',
            status=Transaction.Status.REQUESTED,
            reconciliation_attempts=0,
            created_at=timezone.now() - timedelta(minutes=30),
        )

        # Stale transaction for a disabled user → should NOT be dispatched
        txn_disabled = Transaction.objects.create(
            user=disabled_user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='200.00',
            phone_number='254798765432',
            account_reference='DISABLED',
            checkout_request_id='ws_CO_disabled',
            status=Transaction.Status.REQUESTED,
            reconciliation_attempts=0,
            created_at=timezone.now() - timedelta(minutes=25),
        )

        dispatched = []
        monkeypatch.setattr(
            'apps.payments.tasks.reconcile_transaction.delay',
            lambda tid: dispatched.append(tid),
        )

        with override_settings(
            RECONCILIATION_GRACE_PERIOD_MINUTES=0,
            RECONCILIATION_MAX_ATTEMPTS=10,
        ):
            result = reconcile_stale_transactions()

        assert '1 stale' in result, f'Expected 1, got: {result}'
        assert len(dispatched) == 1
        assert str(txn_active.id) in dispatched
        assert str(txn_disabled.id) not in dispatched, (
            'Disabled user\'s transaction was incorrectly dispatched'
        )

    def test_includes_exactly_two_of_three_users(self, user, django_user_model, monkeypatch):
        """With 3 users but only 2 having stale transactions, only those 2 are dispatched."""
        user_b = django_user_model.objects.create_user(
            username='user_b',
            email='userb@example.com',
            password='testpass',
        )
        user_c = django_user_model.objects.create_user(
            username='user_c',
            email='userc@example.com',
            password='testpass',
        )

        # User A: stale transaction → should be dispatched
        txn_a = Transaction.objects.create(
            user=user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='100.00',
            phone_number='254712345678',
            account_reference='USER-A',
            checkout_request_id='ws_CO_three_a',
            status=Transaction.Status.REQUESTED,
            reconciliation_attempts=0,
            created_at=timezone.now() - timedelta(minutes=30),
        )

        # User B: stale transaction → should be dispatched
        txn_b = Transaction.objects.create(
            user=user_b,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='200.00',
            phone_number='254798765432',
            account_reference='USER-B',
            checkout_request_id='ws_CO_three_b',
            status=Transaction.Status.REQUESTED,
            reconciliation_attempts=0,
            created_at=timezone.now() - timedelta(minutes=25),
        )

        # User C: already resolved (success) → should NOT be dispatched
        txn_c = Transaction.objects.create(
            user=user_c,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount='300.00',
            phone_number='254711111111',
            account_reference='USER-C',
            checkout_request_id='ws_CO_three_c',
            status=Transaction.Status.SUCCESS,  # Already resolved
            reconciliation_attempts=0,
            created_at=timezone.now() - timedelta(minutes=20),
        )

        dispatched = []
        monkeypatch.setattr(
            'apps.payments.tasks.reconcile_transaction.delay',
            lambda tid: dispatched.append(tid),
        )

        with override_settings(
            RECONCILIATION_GRACE_PERIOD_MINUTES=0,
            RECONCILIATION_MAX_ATTEMPTS=10,
        ):
            result = reconcile_stale_transactions()

        assert '2 stale' in result, f'Expected 2, got: {result}'
        assert len(dispatched) == 2
        assert str(txn_a.id) in dispatched
        assert str(txn_b.id) in dispatched
        # User C's transaction should NOT be dispatched
        assert str(txn_c.id) not in dispatched, (
            'User C (resolved) was incorrectly dispatched'
        )

    def test_each_transaction_dispatched_exactly_once(self, user, monkeypatch):
        """Each pending transaction gets dispatched exactly once (no duplicates)."""
        # Create 3 eligible transactions
        txns = []
        for i in range(3):
            txn = Transaction.objects.create(
                user=user,
                transaction_type=Transaction.TransactionType.STK_PUSH,
                amount=f'{(i + 1) * 100}.00',
                phone_number='254712345678',
                account_reference=f'ONCE-{i}',
                checkout_request_id=f'ws_CO_once_{i}',
                status=Transaction.Status.REQUESTED,
                reconciliation_attempts=0,
                created_at=timezone.now() - timedelta(minutes=30 + i),
            )
            txns.append(txn)

        dispatched = []
        monkeypatch.setattr(
            'apps.payments.tasks.reconcile_transaction.delay',
            lambda tid: dispatched.append(tid),
        )

        with override_settings(
            RECONCILIATION_GRACE_PERIOD_MINUTES=0,
            RECONCILIATION_MAX_ATTEMPTS=10,
        ):
            reconcile_stale_transactions()

        # Total dispatches equals number of eligible transactions
        assert len(dispatched) == 3

        # Each transaction appears exactly once
        for txn in txns:
            txn_id_str = str(txn.id)
            count = sum(1 for d in dispatched if d == txn_id_str)
            assert count == 1, (
                f'Transaction {txn.account_reference} ({txn_id_str}) '
                f'was dispatched {count} times, expected exactly 1.'
            )
