import json
import hashlib
import hmac
from datetime import timedelta

import requests as http_requests
from celery import shared_task
from django.conf import settings
from django.db import models
from django.utils import timezone

from django.core.mail import send_mail

from .models import Transaction, WebhookEndpoint
from .daraja import DarajaAPI


@shared_task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    acks_late=True,
)
def deliver_webhook(self, transaction_id, webhook_id):
    """
    Send a transaction update to a registered webhook endpoint.

    Retries up to 3 times with exponential backoff.
    """
    try:
        transaction = Transaction.objects.get(id=transaction_id)
        webhook = WebhookEndpoint.objects.get(id=webhook_id)
    except (Transaction.DoesNotExist, WebhookEndpoint.DoesNotExist):
        return

    event = 'payment.completed' if transaction.status == 'success' else 'payment.failed'

    payload = {
        'event': event,
        'transaction': {
            'id': str(transaction.id),
            'amount': str(transaction.amount),
            'phone_number': transaction.phone_number,
            'receipt_number': transaction.receipt_number,
            'status': transaction.status,
            'result_code': transaction.result_code,
            'result_desc': transaction.result_desc,
            'account_reference': transaction.account_reference,
            'created_at': transaction.created_at.isoformat(),
        },
    }

    try:
        signature = hmac.new(
            webhook.secret.encode(),
            json.dumps(payload).encode(),
            hashlib.sha256,
        ).hexdigest()

        response = http_requests.post(
            webhook.url,
            json=payload,
            headers={
                'X-Lipia-Signature': signature,
                'Content-Type': 'application/json',
                'User-Agent': 'Lipia-Online-Webhook/1.0',
            },
            timeout=15,
        )

        if response.status_code >= 500:
            self.retry(exc=Exception(f'Webhook returned {response.status_code}'))
            return

        webhook.is_active = response.status_code < 400
        webhook.save(update_fields=['is_active'])

    except Exception as exc:
        try:
            self.retry(exc=exc)
        except Exception:
            pass


@shared_task
def deliver_all_webhooks(transaction_id):
    """Send transaction updates to all active webhook endpoints for a user."""
    try:
        transaction = Transaction.objects.get(id=transaction_id)
    except Transaction.DoesNotExist:
        return

    webhooks = WebhookEndpoint.objects.filter(
        user=transaction.user,
        is_active=True,
    )

    for webhook in webhooks:
        deliver_webhook.delay(str(transaction.id), str(webhook.id))


# ──────────────────────────────────────────────────
# STK Push Reconciliation (Celery Beat)
# ──────────────────────────────────────────────────

@shared_task(
    max_retries=1,
    acks_late=True,
)
def reconcile_transaction(transaction_id):
    """
    Query the Daraja API for a single stale transaction and update its status.

    This is called by the Beat periodic task below, or can be invoked manually
    from the admin or API for on-demand reconciliation.
    """
    try:
        transaction = Transaction.objects.get(id=transaction_id)
    except Transaction.DoesNotExist:
        return

    # Only reconcile transactions still in a non-terminal state
    if transaction.status not in ('pending', 'requested'):
        return

    # Must have a checkout_request_id to query
    if not transaction.checkout_request_id:
        return

    daraja = DarajaAPI()

    try:
        response = daraja.query_stk_status(transaction.checkout_request_id)
    except Exception:
        # Network error — atomic increment via F() to avoid TOCTOU race
        Transaction.objects.filter(id=transaction_id).update(
            reconciliation_attempts=models.F('reconciliation_attempts') + 1,
        )
        return

    result_code = response.get('ResultCode')
    result_desc = response.get('ResultDesc', '')

    # ── Normalize ResultCode to string for safe comparison ──
    # Safaricom may return it as integer (0, 1037) or string ("0", "1037")
    result_code_str = str(result_code) if result_code is not None else ''

    # ── Determine the new status ──
    # ResultCode 0           → payment succeeded
    # ResultCode 1032        → customer cancelled the prompt
    # ResultCode 1037        → Daraja timeout — leave as requested (retry later)
    # Any other code         → terminal failure

    if result_code_str == '0':
        # Extract receipt info from the query response if available
        receipt = (response.get('Receipt') or
                   response.get('MpesaReceiptNumber') or
                   response.get('MpesaReceipt') or '')

        # Use atomic update via F() to avoid TOCTOU races
        update_fields = {
            'status': Transaction.Status.SUCCESS,
            'result_code': '0',
            'result_desc': result_desc,
            'reconciliation_attempts': models.F('reconciliation_attempts') + 1,
            'reconciled_at': timezone.now(),
            'callback_data': response,
        }
        if receipt:
            update_fields['receipt_number'] = receipt

        Transaction.objects.filter(id=transaction_id).update(**update_fields)

        deliver_all_webhooks.delay(str(transaction_id))
        send_reconciliation_notification.delay(str(transaction_id))

    elif result_code_str == '1037':
        # Daraja timed out — don't mark as terminal, let next Beat retry
        Transaction.objects.filter(id=transaction_id).update(
            reconciliation_attempts=models.F('reconciliation_attempts') + 1,
            result_code=result_code_str,
            result_desc=result_desc,
        )

    else:
        # Terminal failure (cancelled, insufficient balance, invalid, etc.)
        Transaction.objects.filter(id=transaction_id).update(
            status=Transaction.Status.FAILED,
            result_code=result_code_str,
            result_desc=result_desc,
            reconciliation_attempts=models.F('reconciliation_attempts') + 1,
            reconciled_at=timezone.now(),
            callback_data=response,
        )

        # Trigger webhooks and send notification for the newly resolved transaction
        deliver_all_webhooks.delay(str(transaction.id))
        send_reconciliation_notification.delay(str(transaction.id))


@shared_task
def reconcile_stale_transactions():
    """
    Celery Beat task — runs periodically to find transactions that were
    initiated via STK Push but never received a callback from Safaricom.

    How it works:
    1. Finds transactions that are 'requested' or 'pending' and have a
       checkout_request_id.
    2. Skips very recent transactions (< 2 min old) to give callbacks time.
    3. Respects a max retry limit to avoid hammering the API.
    4. For each stale transaction, spawns a subtask that queries Daraja
       and updates the status.

    Configuration (in settings.py):
        CELERY_BEAT_SCHEDULE['reconcile-stk-transactions']['schedule']
        RECONCILIATION_GRACE_PERIOD_MINUTES  (default: 2)
        RECONCILIATION_MAX_ATTEMPTS           (default: 10)
    """
    grace_minutes = getattr(settings, 'RECONCILIATION_GRACE_PERIOD_MINUTES', 2)
    max_attempts = getattr(settings, 'RECONCILIATION_MAX_ATTEMPTS', 10)
    cutoff_time = timezone.now() - timedelta(minutes=grace_minutes)

    stale_transactions = Transaction.objects.filter(
        transaction_type=Transaction.TransactionType.STK_PUSH,
        status__in=('pending', 'requested'),
        checkout_request_id__isnull=False,
        user__is_active=True,
    ).exclude(
        checkout_request_id__exact='',
    ).filter(
        created_at__lte=cutoff_time,
        reconciliation_attempts__lt=max_attempts,
    )

    # Cap batch size to avoid flooding Celery after an outage
    max_batch = getattr(settings, 'RECONCILIATION_BATCH_SIZE', 200)
    transaction_ids = list(
        stale_transactions.values_list('id', flat=True)[:max_batch]
    )
    count = len(transaction_ids)

    for tid in transaction_ids:
        reconcile_transaction.delay(str(tid))

    return f'Reconciliation complete: {count} stale transactions processed'


# ──────────────────────────────────────────────────
# Reconciliation Notifications
# ──────────────────────────────────────────────────

@shared_task
def send_reconciliation_notification(transaction_id):
    """
    Send an email notification to the transaction owner when a pending
    transaction is reconciled via the dashboard or Celery Beat.

    Uses the user's email from their profile. Falls back silently if
    the transaction or user is not found.
    """
    try:
        transaction = Transaction.objects.select_related('user').get(id=transaction_id)
    except Transaction.DoesNotExist:
        return

    user = transaction.user
    if not user.email:
        return  # No email on file — skip silently

    received = transaction.status == 'success'
    subject = (
        '✅ Payment Received — Lipia Online'
        if received
        else '❌ Payment Failed — Lipia Online'
    )

    receipt_line = (
        f'Receipt Number: {transaction.receipt_number}\n'
        if transaction.receipt_number
        else ''
    )

    message = (
        f'Hi {user.username or "there"},\n\n'
        f'Your STK Push transaction has been reconciled.\n\n'
        f'Status: {"✅ Success" if received else "❌ Failed"}\n'
        f'Amount: KES {transaction.amount}\n'
        f'Phone: {transaction.phone_number}\n'
        f'Reference: {transaction.account_reference}\n'
        f'{receipt_line}'
        f'Reconciled: {timezone.now().strftime("%Y-%m-%d %H:%M:%S")}\n\n'
        f'View your transactions in the dashboard:\n'
        f'{getattr(settings, "SITE_URL", "http://localhost:3000")}/dashboard/\n'
    )

    send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=True,
    )
