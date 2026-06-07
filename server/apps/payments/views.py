from rest_framework import status, generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Transaction, PaymentLink, WebhookEndpoint
from .serializers import (
    TransactionSerializer,
    STKPushRequestSerializer,
    STKPushQuerySerializer,
    PaymentLinkSerializer,
    WebhookEndpointSerializer,
    ReconciliationResultSerializer,
)
from .daraja import DarajaAPI
from .tasks import deliver_all_webhooks, send_reconciliation_notification, reconcile_transaction as reconcile_transaction_task
from django.utils import timezone
from datetime import timedelta


class STKPushView(APIView):
    """Initiate an STK Push payment to a customer's phone."""

    permission_classes = (permissions.IsAuthenticated,)

    def post(self, request):
        serializer = STKPushRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        daraja = DarajaAPI()
        try:
            response = daraja.stk_push(
                phone_number=serializer.validated_data['phone_number'],
                amount=serializer.validated_data['amount'],
                account_reference=serializer.validated_data['account_reference'],
                transaction_desc=serializer.validated_data.get('transaction_desc', 'Payment'),
            )
        except Exception as e:
            return Response(
                {'error': f'Payment initiation failed: {str(e)}'},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        # Save transaction record
        transaction = Transaction.objects.create(
            user=request.user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            amount=serializer.validated_data['amount'],
            phone_number=serializer.validated_data['phone_number'],
            account_reference=serializer.validated_data['account_reference'],
            merchant_request_id=response.get('MerchantRequestID', ''),
            checkout_request_id=response.get('CheckoutRequestID', ''),
            response_code=response.get('ResponseCode', ''),
            response_description=response.get('ResponseDescription', ''),
            status=Transaction.Status.REQUESTED,
            ip_address=request.META.get('REMOTE_ADDR'),
        )

        return Response(
            TransactionSerializer(transaction).data,
            status=status.HTTP_201_CREATED,
        )


class STKPushQueryView(APIView):
    """Query the status of an STK Push transaction."""

    permission_classes = (permissions.IsAuthenticated,)

    def post(self, request):
        serializer = STKPushQuerySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        checkout_request_id = serializer.validated_data['checkout_request_id']

        daraja = DarajaAPI()
        try:
            response = daraja.query_stk_status(checkout_request_id)
        except Exception as e:
            return Response(
                {'error': f'Status query failed: {str(e)}'},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        return Response(response)


class TransactionListView(generics.ListAPIView):
    """List all transactions for the authenticated user."""

    serializer_class = TransactionSerializer

    def get_queryset(self):
        return Transaction.objects.filter(user=self.request.user)


class TransactionDetailView(generics.RetrieveAPIView):
    """Get details of a specific transaction."""

    serializer_class = TransactionSerializer

    def get_queryset(self):
        return Transaction.objects.filter(user=self.request.user)


class DarajaCallbackView(APIView):
    """Handle callbacks from Safaricom Daraja API."""

    permission_classes = (permissions.AllowAny,)

    def post(self, request):
        daraja = DarajaAPI()
        result = daraja.verify_callback(request.data)

        # Update transaction in database
        try:
            transaction = Transaction.objects.get(
                checkout_request_id=result['checkout_request_id']
            )
            transaction.status = (
                Transaction.Status.SUCCESS if result['is_success']
                else Transaction.Status.FAILED
            )
            transaction.receipt_number = result['receipt_number']
            transaction.result_code = result['result_code']
            transaction.result_desc = result['result_desc']
            transaction.callback_data = request.data
            transaction.save()

            # Trigger webhooks asynchronously via Celery
            deliver_all_webhooks.delay(str(transaction.id))

        except Transaction.DoesNotExist:
            pass

        return Response({'ResultCode': 0, 'ResultDesc': 'Success'})


class PaymentLinkListCreateView(generics.ListCreateAPIView):
    """List and create payment links."""

    serializer_class = PaymentLinkSerializer

    def get_queryset(self):
        return PaymentLink.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class PaymentLinkDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Get, update, or delete a payment link."""

    serializer_class = PaymentLinkSerializer

    def get_queryset(self):
        return PaymentLink.objects.filter(user=self.request.user)


class WebhookListCreateView(generics.ListCreateAPIView):
    """List and create webhook endpoints."""

    serializer_class = WebhookEndpointSerializer

    def get_queryset(self):
        return WebhookEndpoint.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class WebhookDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Get, update, or delete a webhook endpoint."""

    serializer_class = WebhookEndpointSerializer

    def get_queryset(self):
        return WebhookEndpoint.objects.filter(user=self.request.user)


# ──────────────────────────────────────────────
# STK Push Reconciliation
# ──────────────────────────────────────────────

class ReconciliationView(APIView):
    """
    View pending transactions and trigger manual reconciliation.

    GET  /api/payments/reconciliation/    → List stale/pending transactions
    POST /api/payments/reconciliation/    → Reconcile ALL pending transactions
    POST /api/payments/reconciliation/<id>/ → Reconcile a specific transaction
    """

    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request):
        """
        Return pending transactions and recently reconciled ones.

        Pending:  transactions still waiting for a callback.
        Reconciled: recently resolved transactions (success/failed with
                     reconciled_at set), ordered by most recently reconciled.
        """
        now = timezone.now()

        # ── Pending ──
        pending_qs = Transaction.objects.filter(
            user=request.user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            status__in=('pending', 'requested'),
        ).exclude(checkout_request_id__exact='').order_by('-created_at')

        pending_list = []
        for txn in pending_qs:
            age_seconds = (now - txn.created_at).total_seconds()
            pending_list.append({
                'id': txn.id,
                'amount': str(txn.amount),
                'phone_number': txn.phone_number,
                'account_reference': txn.account_reference,
                'status': txn.status,
                'checkout_request_id': txn.checkout_request_id,
                'reconciliation_attempts': txn.reconciliation_attempts,
                'age_seconds': int(age_seconds),
                'created_at': txn.created_at.isoformat(),
            })

        # ── Recently Reconciled ──
        reconciled_qs = Transaction.objects.filter(
            user=request.user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            status__in=('success', 'failed'),
            reconciled_at__isnull=False,
        ).order_by('-reconciled_at')[:10]

        reconciled_list = []
        for txn in reconciled_qs:
            reconciled_list.append({
                'id': txn.id,
                'amount': str(txn.amount),
                'phone_number': txn.phone_number,
                'account_reference': txn.account_reference,
                'status': txn.status,
                'checkout_request_id': txn.checkout_request_id,
                'receipt_number': txn.receipt_number or '',
                'result_code': txn.result_code or '',
                'result_desc': txn.result_desc or '',
                'reconciliation_attempts': txn.reconciliation_attempts,
                'reconciled_at': txn.reconciled_at.isoformat() if txn.reconciled_at else '',
                'created_at': txn.created_at.isoformat(),
            })

        return Response({
            'pending': {
                'count': len(pending_list),
                'results': pending_list,
            },
            'reconciled': reconciled_list,
        })

    def post(self, request, pk=None):
        """
        Reconcile a specific transaction (if pk provided) or all pending ones.

        This queries the Daraja STK Query API to check the actual status
        and updates the transaction record accordingly.
        """
        if pk:
            # Reconcile a single transaction
            return self._reconcile_single(request, pk)

        # Reconcile all pending transactions for this user
        return self._reconcile_all(request)

    def _reconcile_single(self, request, pk):
        try:
            transaction = Transaction.objects.get(
                id=pk,
                user=request.user,
                status__in=('pending', 'requested', 'failed'),
            )
        except Transaction.DoesNotExist:
            return Response(
                {'error': 'Transaction not found or already resolved'},
                status=status.HTTP_404_NOT_FOUND,
            )

        if not transaction.checkout_request_id:
            return Response(
                {'error': 'Transaction has no checkout_request_id to query'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        previous_status = transaction.status

        # Query Daraja synchronously for immediate feedback.
        # The Daraja API call has its own try/except so network errors get a
        # specific error message. The outer block catches unexpected errors
        # (DB failure, Celery issue, serialization error, etc.) and returns
        # a friendly 502 instead of a raw 500.
        daraja = DarajaAPI()
        try:
            response = daraja.query_stk_status(transaction.checkout_request_id)
        except Exception as e:
            return Response(
                {
                    'error': f'Daraja query failed: {str(e)}',
                    'reconciliation_attempts': transaction.reconciliation_attempts + 1,
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

        try:
            result_code = response.get('ResultCode')
            result_desc = response.get('ResultDesc', '')
            result_code_str = str(result_code) if result_code is not None else ''

            if result_code_str == '0':
                receipt = (response.get('Receipt') or
                           response.get('MpesaReceiptNumber') or
                           response.get('MpesaReceipt') or '')
                transaction.status = Transaction.Status.SUCCESS
                transaction.result_code = '0'
                transaction.result_desc = result_desc
                transaction.receipt_number = receipt
                transaction.callback_data = response
                message = '✅ Payment confirmed!'

            elif result_code_str == '1037':
                transaction.result_code = result_code_str
                transaction.result_desc = result_desc
                transaction.reconciliation_attempts += 1
                transaction.save(update_fields=[
                    'result_code', 'result_desc', 'reconciliation_attempts',
                ])
                # Trigger async reconciliation for retry
                reconcile_transaction_task.delay(str(transaction.id))
                return Response({
                    'id': transaction.id,
                    'status': transaction.status,
                    'previous_status': previous_status,
                    'receipt_number': '',
                    'result_code': result_code_str,
                    'result_desc': result_desc,
                    'reconciliation_attempts': transaction.reconciliation_attempts,
                    'message': '⏳ Daraja timed out — retrying automatically...',
                })

            else:
                transaction.status = Transaction.Status.FAILED
                transaction.result_code = result_code_str
                transaction.result_desc = result_desc
                transaction.callback_data = response
                message = f'❌ Payment failed: {result_desc}'

            transaction.reconciled_at = timezone.now()
            transaction.reconciliation_attempts += 1
            transaction.save()

            # Trigger webhooks and send notification if status changed
            if transaction.status != previous_status:
                deliver_all_webhooks.delay(str(transaction.id))
                send_reconciliation_notification.delay(str(transaction.id))

            result = ReconciliationResultSerializer({
                'id': transaction.id,
                'status': transaction.status,
                'previous_status': previous_status,
                'receipt_number': transaction.receipt_number or '',
                'result_code': transaction.result_code or '',
                'result_desc': transaction.result_desc or '',
                'reconciliation_attempts': transaction.reconciliation_attempts,
                'message': message,
            }).data

            return Response(result)

        except Exception as e:
            # Catch any unexpected error — DB failure, Celery issue, etc.
            return Response(
                {
                    'error': 'Reconciliation processing failed',
                    'detail': str(e),
                    'reconciliation_attempts': transaction.reconciliation_attempts + 1,
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

    def _reconcile_all(self, request):
        """Trigger async reconciliation for all pending transactions."""
        pending = Transaction.objects.filter(
            user=request.user,
            transaction_type=Transaction.TransactionType.STK_PUSH,
            status__in=('pending', 'requested'),
        ).exclude(checkout_request_id__exact='')

        count = pending.count()
        for txn in pending:
            reconcile_transaction_task.delay(str(txn.id))

        return Response({
            'message': f'Reconciliation triggered for {count} pending transaction(s)',
            'count': count,
        })