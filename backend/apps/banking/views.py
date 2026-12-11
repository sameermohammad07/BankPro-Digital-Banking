import csv
import math
import os
import secrets
from io import BytesIO
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.db import transaction
from django.db.models import Sum, Q, Count, F
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.core.mail import send_mail
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.http import urlsafe_base64_decode
from rest_framework import generics, status, viewsets, filters, serializers
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated, IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle
from rest_framework.pagination import PageNumberPagination
from .models import (
    CustomerProfile,
    EmailVerification,
    BankAccount,
    Beneficiary,
    Transaction,
    TransactionLedger,
    BillPayment,
    LoanApplication,
    DepositProduct,
    BankCard,
    Notification,
    AuditLog,
    PinResetToken,
)
from .serializers import (
    RegisterSerializer,
    ProfileSerializer,
    AccountSerializer,
    BeneficiarySerializer,
    TransactionSerializer,
    BillPaymentSerializer,
    LoanSerializer,
    DepositSerializer,
    CardSerializer,
    NotificationSerializer,
)

User = get_user_model()


def notify(user, title, message, category="account"):
    Notification.objects.create(
        owner=user, title=title, message=message, category=category
    )


def record_failed_transaction(
    request,
    kind,
    amount,
    sender=None,
    receiver=None,
    key=None,
    reason="Transaction failed",
):
    tx = Transaction.objects.create(
        sender=sender,
        receiver=receiver,
        initiated_by=request.user,
        kind=kind,
        amount=amount,
        status="failed",
        description=reason,
        idempotency_key=key,
    )
    notify(
        request.user,
        "Transaction not completed",
        f"{reason}. Ref {tx.reference}.",
        "transaction",
    )
    audit(request, "transaction.failed", tx, {"reason": reason})
    return tx


def audit(request, action, obj=None, detail=None):
    AuditLog.objects.create(
        actor=request.user if request.user.is_authenticated else None,
        action=action,
        object_type=obj.__class__.__name__ if obj else "",
        object_id=str(obj.pk) if obj else "",
        detail=detail or {},
        ip_address=request.META.get("REMOTE_ADDR"),
    )


class AuthThrottle(AnonRateThrottle):
    scope = "auth"


class SensitiveThrottle(UserRateThrottle):
    scope = "sensitive"


PIN_MAX_ATTEMPTS = 5
PIN_LOCK_DURATION = timedelta(minutes=15)


def verify_transaction_pin(user, submitted_pin):
    profile, _ = CustomerProfile.objects.select_for_update().get_or_create(user=user)
    if not profile.transaction_pin:
        return Response(
            {"detail": "Set up your transaction PIN before making this transaction."},
            status=400,
        )
    now = timezone.now()
    if profile.pin_locked_until and profile.pin_locked_until > now:
        minutes = max(
            1, math.ceil((profile.pin_locked_until - now).total_seconds() / 60)
        )
        return Response(
            {
                "detail": (
                    "Too many incorrect PIN attempts. "
                    f"Try again in {minutes} minute(s)."
                )
            },
            status=423,
        )
    if profile.pin_locked_until:
        profile.pin_failed_attempts = 0
        profile.pin_locked_until = None
        profile.save(update_fields=["pin_failed_attempts", "pin_locked_until"])
    if not profile.check_pin(submitted_pin):
        profile.pin_failed_attempts += 1
        if profile.pin_failed_attempts >= PIN_MAX_ATTEMPTS:
            profile.pin_locked_until = now + PIN_LOCK_DURATION
            detail = (
                "Too many incorrect PIN attempts. Transaction PIN verification "
                "is locked for 15 minutes."
            )
            response_status = 423
        else:
            remaining = PIN_MAX_ATTEMPTS - profile.pin_failed_attempts
            detail = f"Transaction PIN is incorrect. {remaining} attempt(s) remaining before a 15-minute lock."
            response_status = 403
        profile.save(update_fields=["pin_failed_attempts", "pin_locked_until"])
        return Response({"detail": detail}, status=response_status)
    if profile.pin_failed_attempts or profile.pin_locked_until:
        profile.pin_failed_attempts = 0
        profile.pin_locked_until = None
        profile.save(update_fields=["pin_failed_attempts", "pin_locked_until"])
    return None


def validate_new_transaction_pin(user, request_data):
    pin = str(request_data.get("new_pin", ""))
    confirmation = str(request_data.get("confirm_pin", ""))
    if not pin.isascii() or not pin.isdigit() or len(pin) != 6:
        return None, Response(
            {"detail": "Choose a transaction PIN containing exactly six digits."},
            status=400,
        )
    if pin != confirmation:
        return None, Response(
            {"detail": "Transaction PIN and confirmation do not match."}, status=400
        )
    if user.check_password(pin):
        return None, Response(
            {"detail": "Transaction PIN must differ from your login password."},
            status=400,
        )
    return pin, None


class LoginView(TokenObtainPairView):
    throttle_classes = [AuthThrottle]


class RegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]
    throttle_classes = [AuthThrottle]

    def create(self, request, *args, **kwargs):
        response = super().create(request, *args, **kwargs)
        user = User.objects.get(email=response.data["email"])
        token = secrets.token_urlsafe(32)
        EmailVerification.objects.update_or_create(
            owner=user,
            defaults={
                "token": token,
                "expires_at": timezone.now() + timedelta(hours=24),
            },
        )
        send_mail(
            "Verify your BankPro demo email",
            f"Your demo verification code is {token}. Submit it in the BankPro email verification screen.",
            None,
            [user.email],
            fail_silently=True,
        )
        response.data = {
            "message": "Demo profile created. A verification code has been sent using the configured email backend.",
            "email": user.email,
        }
        return response


class SendVerificationView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [AuthThrottle]

    def post(self, request):
        if request.user.profile.email_verified:
            return Response({"detail": "Email is already verified."})
        token = secrets.token_urlsafe(32)
        EmailVerification.objects.update_or_create(
            owner=request.user,
            defaults={
                "token": token,
                "expires_at": timezone.now() + timedelta(hours=24),
            },
        )
        send_mail(
            "Verify your BankPro demo email",
            f"Your demo verification code is {token}.",
            None,
            [request.user.email],
            fail_silently=True,
        )
        return Response(
            {
                "detail": "If email delivery is configured, a verification code has been sent."
            }
        )


class VerifyEmailView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [AuthThrottle]

    def post(self, request):
        token = str(request.data.get("token", ""))
        try:
            record = EmailVerification.objects.select_related("owner__profile").get(
                token=token, expires_at__gt=timezone.now()
            )
        except EmailVerification.DoesNotExist:
            return Response(
                {"detail": "Verification code is invalid or expired."}, status=400
            )
        record.owner.profile.email_verified = True
        record.owner.profile.save(update_fields=["email_verified"])
        record.delete()
        return Response({"detail": "Demo email verified."})


class ForgotPasswordView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [AuthThrottle]

    def post(self, request):
        email = str(request.data.get("email", "")).strip().lower()
        user = User.objects.filter(email=email, is_active=True).first()
        if user:
            from django.utils.http import urlsafe_base64_encode
            from django.utils.encoding import force_bytes

            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = PasswordResetTokenGenerator().make_token(user)
            send_mail(
                "Reset your BankPro demo password",
                f"Reset link: http://localhost:5173/reset-password/{uid}/{token}",
                None,
                [email],
                fail_silently=True,
            )
        return Response(
            {
                "detail": "If an active account matches that address, a reset link has been sent using the configured email backend."
            }
        )


class ResetPasswordView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [AuthThrottle]

    def post(self, request):
        try:
            uid = urlsafe_base64_decode(request.data.get("uid", "")).decode()
            user = User.objects.get(pk=uid, is_active=True)
        except Exception:
            return Response({"detail": "Reset link is invalid or expired."}, status=400)
        if not PasswordResetTokenGenerator().check_token(
            user, request.data.get("token", "")
        ):
            return Response({"detail": "Reset link is invalid or expired."}, status=400)
        password = str(request.data.get("password", ""))
        try:
            validate_password(password, user)
        except Exception as exc:
            return Response({"password": list(exc.messages)}, status=400)
        user.set_password(password)
        user.save(update_fields=["password"])
        return Response(
            {"detail": "Password reset complete. Sign in with your new password."}
        )


class ChangePasswordView(APIView):
    throttle_classes = [SensitiveThrottle]

    def post(self, request):
        if not request.user.check_password(
            str(request.data.get("current_password", ""))
        ):
            return Response({"detail": "Current password is incorrect."}, status=400)
        password = str(request.data.get("new_password", ""))
        try:
            validate_password(password, request.user)
        except Exception as exc:
            return Response({"new_password": list(exc.messages)}, status=400)
        request.user.set_password(password)
        request.user.save(update_fields=["password"])
        return Response(
            {"detail": "Password changed. Sign in again with the new password."}
        )


class ChangePinView(APIView):
    throttle_classes = [SensitiveThrottle]

    @transaction.atomic
    def post(self, request):
        error = verify_transaction_pin(request.user, request.data.get("current_pin"))
        if error:
            if error.status_code == 403:
                error.data["detail"] = error.data["detail"].replace(
                    "Transaction PIN is incorrect.",
                    "Current transaction PIN is incorrect.",
                )
            return error
        pin, error = validate_new_transaction_pin(request.user, request.data)
        if error:
            return error
        profile = CustomerProfile.objects.get(user=request.user)
        profile.set_pin(pin)
        profile.save(update_fields=["transaction_pin"])
        audit(request, "customer.pin_changed", profile)
        return Response({"detail": "Transaction PIN updated."})


class SetupPinView(APIView):
    throttle_classes = [SensitiveThrottle]

    @transaction.atomic
    def post(self, request):
        profile, _ = CustomerProfile.objects.select_for_update().get_or_create(
            user=request.user
        )
        if profile.transaction_pin:
            return Response(
                {
                    "detail": (
                        "A transaction PIN is already set. Change or reset it instead."
                    )
                },
                status=400,
            )
        pin, error = validate_new_transaction_pin(request.user, request.data)
        if error:
            return error
        profile.set_pin(pin)
        profile.save(update_fields=["transaction_pin"])
        audit(request, "customer.pin_set", profile)
        return Response({"detail": "Transaction PIN set successfully."}, status=201)


class ForgotPinView(APIView):
    throttle_classes = [SensitiveThrottle]

    def post(self, request):
        profile, _ = CustomerProfile.objects.get_or_create(user=request.user)
        if not profile.email_verified:
            return Response(
                {
                    "detail": (
                        "Verify your email address before resetting your transaction PIN."
                    )
                },
                status=400,
            )
        token = secrets.token_urlsafe(32)
        PinResetToken.objects.update_or_create(
            user=request.user,
            defaults={
                "token_hash": make_password(token),
                "expires_at": timezone.now() + timedelta(minutes=15),
            },
        )
        send_mail(
            "Reset your BankPro transaction PIN",
            f"Your transaction PIN reset code is {token}. It expires in 15 minutes.",
            None,
            [request.user.email],
        )
        return Response(
            {"detail": "A PIN reset code was sent to your verified email address."}
        )


class ResetPinView(APIView):
    throttle_classes = [SensitiveThrottle]

    @transaction.atomic
    def post(self, request):
        code = str(request.data.get("reset_code", ""))
        reset_token = (
            PinResetToken.objects.select_for_update()
            .filter(user=request.user, expires_at__gt=timezone.now())
            .first()
        )
        if not reset_token or not check_password(code, reset_token.token_hash):
            return Response(
                {"detail": "PIN reset code is invalid or expired. Request a new code."},
                status=400,
            )
        pin, error = validate_new_transaction_pin(request.user, request.data)
        if error:
            return error
        profile, _ = CustomerProfile.objects.select_for_update().get_or_create(
            user=request.user
        )
        profile.set_pin(pin)
        profile.pin_failed_attempts = 0
        profile.pin_locked_until = None
        profile.save(
            update_fields=[
                "transaction_pin",
                "pin_failed_attempts",
                "pin_locked_until",
            ]
        )
        reset_token.delete()
        audit(request, "customer.pin_reset", profile)
        return Response({"detail": "Transaction PIN reset successfully."})


class LogoutView(APIView):
    def post(self, request):
        try:
            RefreshToken(request.data["refresh"]).blacklist()
        except Exception:
            return Response(
                {"detail": "Refresh session is invalid or expired."}, status=400
            )
        return Response(status=205)


class MeView(APIView):
    def get(self, request):
        profile, _ = CustomerProfile.objects.get_or_create(user=request.user)
        return Response(
            {
                "id": request.user.id,
                "email": request.user.email,
                "name": request.user.get_full_name(),
                "is_staff": request.user.is_staff,
                "email_verified": profile.email_verified,
                "profile_complete": bool(profile.phone),
                "transaction_pin_set": bool(profile.transaction_pin),
            }
        )


class ProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = ProfileSerializer

    # scoped to the authenticated user
    def get_object(self):
        CustomerProfile.objects.get_or_create(user=self.request.user)
        return self.request.user


class AccountViewSet(viewsets.ModelViewSet):
    serializer_class = AccountSerializer

    def get_queryset(self):
        return BankAccount.objects.filter(owner=self.request.user).order_by(
            "created_at"
        )

    def perform_create(self, serializer):
        if self.get_queryset().count() >= 5:
            from rest_framework.exceptions import ValidationError

            raise ValidationError("Demo account limit is five accounts per customer.")
        serializer.save(owner=self.request.user)
        audit(self.request, "account.opened", serializer.instance)

    def destroy(self, request, *args, **kwargs):
        account = self.get_object()
        if account.balance != 0:
            return Response(
                {
                    "detail": "Transfer or withdraw the available balance before requesting closure."
                },
                status=400,
            )
        account.status = "closed"
        account.save(update_fields=["status"])
        audit(request, "account.closed", account)
        return Response(status=204)

    @action(detail=True, methods=["get"])
    def statement(self, request, pk=None):
        account = self.get_object()
        rows = (
            TransactionLedger.objects.filter(account=account)
            .select_related("transaction")
            .order_by("-created_at")[:500]
        )
        return Response(
            [
                {
                    "reference": x.transaction.reference,
                    "date": x.created_at,
                    "direction": x.direction,
                    "amount": x.amount,
                    "balance_after": x.balance_after,
                    "description": x.transaction.description,
                }
                for x in rows
            ]
        )


class BeneficiaryViewSet(viewsets.ModelViewSet):
    serializer_class = BeneficiarySerializer

    def get_queryset(self):
        return Beneficiary.objects.filter(owner=self.request.user).select_related(
            "account", "account__owner"
        )

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class TransactionViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = TransactionSerializer

    class Pagination(PageNumberPagination):
        page_size = 25
        page_size_query_param = "page_size"
        max_page_size = 100

    pagination_class = Pagination

    def get_queryset(self):
        qs = (
            Transaction.objects.filter(
                Q(sender__owner=self.request.user)
                | Q(receiver__owner=self.request.user)
            )
            .select_related("sender", "receiver")
            .distinct()
        )
        p = self.request.query_params
        if p.get("type"):
            qs = qs.filter(kind=p["type"])
        if p.get("status"):
            qs = qs.filter(status=p["status"])
        start_date = parse_date(p["from"]) if p.get("from") else None
        end_date = parse_date(p["to"]) if p.get("to") else None
        if p.get("from") and not start_date:
            raise ValidationError({"from": "Enter a valid date (YYYY-MM-DD)."})
        if p.get("to") and not end_date:
            raise ValidationError({"to": "Enter a valid date (YYYY-MM-DD)."})
        if start_date and end_date and start_date > end_date:
            raise ValidationError({"to": "End date must not precede start date."})
        if start_date:
            qs = qs.filter(created_at__date__gte=start_date)
        if end_date:
            qs = qs.filter(created_at__date__lte=end_date)
        if p.get("account_id"):
            try:
                account_id = int(p["account_id"])
            except (TypeError, ValueError):
                raise ValidationError({"account_id": "Choose a valid account."})
            if not BankAccount.objects.filter(
                id=account_id, owner=self.request.user
            ).exists():
                raise NotFound("Account not found.")
            qs = qs.filter(Q(sender_id=account_id) | Q(receiver_id=account_id))
        if p.get("min_amount"):
            try:
                qs = qs.filter(amount__gte=Decimal(p["min_amount"]))
            except InvalidOperation:
                return qs.none()
        if p.get("max_amount"):
            try:
                qs = qs.filter(amount__lte=Decimal(p["max_amount"]))
            except InvalidOperation:
                return qs.none()
        if p.get("search"):
            qs = qs.filter(
                Q(reference__icontains=p["search"])
                | Q(description__icontains=p["search"])
            )
        if p.get("ordering") in ["amount", "-amount", "created_at", "-created_at"]:
            qs = qs.order_by(p["ordering"])
        return qs


class TransferView(APIView):
    throttle_classes = [SensitiveThrottle]
    """Atomic demo transfer, usable only between active owned/beneficiary accounts."""

    @transaction.atomic
    def post(self, request):
        data = request.data
        try:
            key = serializers.UUIDField().run_validation(data.get("idempotency_key"))
        except serializers.ValidationError:
            return Response(
                {
                    "detail": "A valid idempotency key is required to prevent duplicate transfers."
                },
                status=400,
            )
        pin_error = verify_transaction_pin(request.user, data.get("transaction_pin"))
        if pin_error:
            return pin_error
        existing = Transaction.objects.filter(
            idempotency_key=key, initiated_by=request.user
        ).first()
        if existing:
            return Response(
                TransactionSerializer(existing, context={"request": request}).data,
                status=200,
            )
        try:
            amount = Decimal(str(data.get("amount", "")))
        except InvalidOperation:
            return Response({"detail": "Enter a valid amount."}, status=400)
        if (
            not amount.is_finite()
            or amount <= 0
            or amount.quantize(Decimal("0.01")) != amount
        ):
            return Response(
                {
                    "detail": "Amount must be positive and have at most two decimal places."
                },
                status=400,
            )
        method = str(data.get("method", "IMPS")).upper()
        if method not in {"IMPS", "NEFT", "RTGS"}:
            return Response({"detail": "Choose IMPS, NEFT, or RTGS."}, status=400)
        try:
            sender = BankAccount.objects.get(
                id=data.get("from_account_id"), owner=request.user, status="active"
            )
        except BankAccount.DoesNotExist:
            return Response(
                {"detail": "Choose one of your active accounts."}, status=400
            )
        target_id = data.get("to_account_id")
        beneficiary_id = data.get("beneficiary_id")
        target_number = data.get("account_number")
        try:
            if beneficiary_id:
                receiver = (
                    Beneficiary.objects.select_related("account")
                    .get(
                        id=beneficiary_id, owner=request.user, account__status="active"
                    )
                    .account
                )
            elif target_id:
                receiver = BankAccount.objects.get(
                    id=target_id, owner=request.user, status="active"
                )
            else:
                receiver = BankAccount.objects.get(
                    account_number=target_number, status="active"
                )
        except (BankAccount.DoesNotExist, Beneficiary.DoesNotExist):
            return Response(
                {
                    "detail": "The destination account or saved beneficiary was not found."
                },
                status=400,
            )
        if receiver.id == sender.id:
            return Response(
                {"detail": "Source and destination accounts must differ."}, status=400
            )
        if (
            receiver.owner_id != request.user.id
            and not Beneficiary.objects.filter(
                owner=request.user, account=receiver
            ).exists()
        ):
            return Response(
                {"detail": "Add this customer as a beneficiary before transferring."},
                status=403,
            )
        locked_accounts = {
            account.pk: account
            for account in BankAccount.objects.select_for_update()
            .filter(pk__in=[sender.pk, receiver.pk])
            .order_by("pk")
        }
        sender = locked_accounts.get(sender.pk)
        receiver = locked_accounts.get(receiver.pk)
        if (
            not sender
            or not receiver
            or sender.owner_id != request.user.id
            or sender.status != BankAccount.Status.ACTIVE
            or receiver.status != BankAccount.Status.ACTIVE
        ):
            return Response(
                {"detail": "The source or destination account is no longer active."},
                status=400,
            )
        existing = Transaction.objects.filter(
            idempotency_key=key, initiated_by=request.user
        ).first()
        if existing:
            return Response(
                TransactionSerializer(existing, context={"request": request}).data,
                status=200,
            )
        if amount > Decimal(os.getenv("TRANSFER_LIMIT", "100000.00")):
            tx = record_failed_transaction(
                request,
                "transfer",
                amount,
                sender=sender,
                key=key,
                reason="Configured demo transfer limit exceeded",
            )
            return Response(
                {
                    "detail": "This exceeds the configured demo transfer limit.",
                    "reference": tx.reference,
                },
                status=400,
            )
        if sender.balance < amount:
            tx = record_failed_transaction(
                request,
                "transfer",
                amount,
                sender=sender,
                key=key,
                reason="Insufficient available balance",
            )
            return Response(
                {
                    "detail": "Insufficient available balance.",
                    "reference": tx.reference,
                },
                status=400,
            )
        if sender.balance - amount < sender.minimum_balance:
            tx = record_failed_transaction(
                request,
                "transfer",
                amount,
                sender=sender,
                key=key,
                reason="Minimum balance requirement would be breached",
            )
            return Response(
                {
                    "detail": "This transfer would take the account below its minimum balance.",
                    "reference": tx.reference,
                },
                status=400,
            )
        debited = BankAccount.objects.filter(
            pk=sender.pk,
            owner=request.user,
            status=BankAccount.Status.ACTIVE,
            balance__gte=amount + sender.minimum_balance,
        ).update(balance=F("balance") - amount)
        if not debited:
            sender.refresh_from_db()
            reason = (
                "Insufficient available balance"
                if sender.balance < amount
                else "Minimum balance requirement would be breached"
            )
            tx = record_failed_transaction(
                request,
                "transfer",
                amount,
                sender=sender,
                key=key,
                reason=reason,
            )
            return Response(
                {"detail": reason + ".", "reference": tx.reference}, status=400
            )
        credited = BankAccount.objects.filter(
            pk=receiver.pk, status=BankAccount.Status.ACTIVE
        ).update(balance=F("balance") + amount)
        if not credited:
            raise ValidationError(
                {
                    "detail": "The destination account became inactive; transfer rolled back."
                }
            )
        sender.refresh_from_db()
        receiver.refresh_from_db()
        tx = Transaction.objects.create(
            sender=sender,
            receiver=receiver,
            initiated_by=request.user,
            kind="transfer",
            amount=amount,
            description=str(data.get("remarks", "Money transfer"))[:180],
            idempotency_key=key,
            channel=method,
        )
        TransactionLedger.objects.bulk_create(
            [
                TransactionLedger(
                    transaction=tx,
                    account=sender,
                    direction="debit",
                    amount=amount,
                    balance_after=sender.balance,
                ),
                TransactionLedger(
                    transaction=tx,
                    account=receiver,
                    direction="credit",
                    amount=amount,
                    balance_after=receiver.balance,
                ),
            ]
        )
        notify(
            request.user,
            "Transfer complete",
            f"₹{amount:,.2f} sent. Ref {tx.reference}.",
            "transaction",
        )
        notify(
            receiver.owner,
            "Money received",
            f"₹{amount:,.2f} received. Ref {tx.reference}.",
            "transaction",
        )
        audit(
            request,
            "transfer.completed",
            tx,
            {"amount": str(amount), "channel": tx.channel},
        )
        return Response(
            TransactionSerializer(tx, context={"request": request}).data, status=201
        )


class CashActionView(APIView):
    throttle_classes = [SensitiveThrottle]

    @transaction.atomic
    def post(self, request):
        data = request.data
        kind = data.get("kind")
        account_id = data.get("account_id")
        if kind not in ["deposit", "withdrawal"]:
            return Response({"detail": "Use deposit or withdrawal."}, status=400)
        try:
            key = serializers.UUIDField().run_validation(data.get("idempotency_key"))
        except serializers.ValidationError:
            return Response(
                {
                    "detail": "A valid idempotency key is required to prevent duplicate cash actions."
                },
                status=400,
            )
        pin_error = verify_transaction_pin(request.user, data.get("transaction_pin"))
        if pin_error:
            return pin_error
        existing = Transaction.objects.filter(
            idempotency_key=key, initiated_by=request.user
        ).first()
        if existing:
            return Response(
                TransactionSerializer(existing, context={"request": request}).data,
                status=200,
            )
        try:
            amount = Decimal(str(data.get("amount", "")))
        except InvalidOperation:
            return Response({"detail": "Enter a valid amount."}, status=400)
        if (
            not amount.is_finite()
            or amount <= 0
            or amount.quantize(Decimal("0.01")) != amount
        ):
            return Response(
                {"detail": "Amount must be positive and use at most two decimals."},
                status=400,
            )
        try:
            account = BankAccount.objects.select_for_update().get(
                id=account_id, owner=request.user, status="active"
            )
        except BankAccount.DoesNotExist:
            return Response(
                {"detail": "Choose one of your active accounts."}, status=400
            )
        channel = str(data.get("channel", "cash")).lower()
        allowed_channels = (
            {"cash", "bank", "upi"} if kind == "deposit" else {"cash", "atm"}
        )
        if channel not in allowed_channels:
            return Response(
                {"detail": "Choose a supported simulated cash channel."}, status=400
            )
        if kind == "withdrawal":
            daily_limit = Decimal(os.getenv("DAILY_WITHDRAWAL_LIMIT", "50000.00"))
            already_withdrawn = Transaction.objects.filter(
                sender=account,
                kind="withdrawal",
                status="completed",
                created_at__date=timezone.localdate(),
            ).aggregate(v=Sum("amount"))["v"] or Decimal("0")
            if already_withdrawn + amount > daily_limit:
                tx = record_failed_transaction(
                    request,
                    kind,
                    amount,
                    sender=account,
                    key=key,
                    reason="Daily withdrawal limit exceeded",
                )
                return Response(
                    {
                        "detail": "This withdrawal exceeds the daily demo limit.",
                        "reference": tx.reference,
                    },
                    status=400,
                )
        if kind == "withdrawal" and account.balance < amount:
            tx = record_failed_transaction(
                request,
                kind,
                amount,
                sender=account,
                key=key,
                reason="Insufficient available balance",
            )
            return Response(
                {
                    "detail": "Insufficient available balance.",
                    "reference": tx.reference,
                },
                status=400,
            )
        if kind == "withdrawal" and account.balance - amount < account.minimum_balance:
            tx = record_failed_transaction(
                request,
                kind,
                amount,
                sender=account,
                key=key,
                reason="Minimum balance requirement would be breached",
            )
            return Response(
                {
                    "detail": "This withdrawal would take the account below its minimum balance.",
                    "reference": tx.reference,
                },
                status=400,
            )
        if kind == "withdrawal":
            changed = BankAccount.objects.filter(
                pk=account.pk,
                owner=request.user,
                status=BankAccount.Status.ACTIVE,
                balance__gte=amount + account.minimum_balance,
            ).update(balance=F("balance") - amount)
            if not changed:
                account.refresh_from_db()
                reason = (
                    "Insufficient available balance"
                    if account.balance < amount
                    else "Minimum balance requirement would be breached"
                )
                tx = record_failed_transaction(
                    request,
                    kind,
                    amount,
                    sender=account,
                    key=key,
                    reason=reason,
                )
                return Response(
                    {"detail": reason + ".", "reference": tx.reference}, status=400
                )
        else:
            changed = BankAccount.objects.filter(
                pk=account.pk, owner=request.user, status=BankAccount.Status.ACTIVE
            ).update(balance=F("balance") + amount)
            if not changed:
                return Response({"detail": "Account is no longer active."}, status=400)
        account.refresh_from_db()
        tx = Transaction.objects.create(
            sender=account if kind == "withdrawal" else None,
            receiver=account if kind == "deposit" else None,
            initiated_by=request.user,
            kind=kind,
            amount=amount,
            idempotency_key=key,
            description=f"Simulated {channel} {kind}",
            channel=channel,
        )
        TransactionLedger.objects.create(
            transaction=tx,
            account=account,
            direction="credit" if kind == "deposit" else "debit",
            amount=amount,
            balance_after=account.balance,
        )
        notify(
            request.user,
            f"{kind.title()} complete",
            f"₹{amount:,.2f} {kind} recorded. Ref {tx.reference}.",
            "transaction",
        )
        audit(request, f"{kind}.completed", tx)
        return Response(
            TransactionSerializer(tx, context={"request": request}).data, status=201
        )


class BillPaymentViewSet(viewsets.ModelViewSet):
    serializer_class = BillPaymentSerializer
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return BillPayment.objects.filter(owner=self.request.user).select_related(
            "transaction"
        )

    @transaction.atomic
    def perform_create(self, serializer):
        request = self.request
        data = serializer.validated_data
        account_id = data.pop("account_id")
        amount = data.pop("amount")
        try:
            account = BankAccount.objects.select_for_update().get(
                id=account_id, owner=request.user, status="active"
            )
        except BankAccount.DoesNotExist:
            from rest_framework.exceptions import ValidationError

            raise ValidationError({"account_id": "Choose one of your active accounts."})
        scheduled = data.get("scheduled_for")
        is_future = bool(scheduled and scheduled > timezone.localdate())
        if not is_future and account.balance < amount:
            from rest_framework.exceptions import ValidationError

            raise ValidationError({"amount": "Insufficient available balance."})
        if not is_future and account.balance - amount < account.minimum_balance:
            from rest_framework.exceptions import ValidationError

            raise ValidationError(
                {
                    "amount": "This bill payment would take the account below its minimum balance."
                }
            )
        if not is_future:
            account.balance -= amount
            account.save(update_fields=["balance"])
        tx = Transaction.objects.create(
            sender=account,
            initiated_by=request.user,
            kind="bill_payment",
            amount=amount,
            status="pending" if is_future else "completed",
            description=f"{data['category'].title()} bill payment"
            + (" (scheduled demo)" if is_future else ""),
        )
        if not is_future:
            TransactionLedger.objects.create(
                transaction=tx,
                account=account,
                direction="debit",
                amount=amount,
                balance_after=account.balance,
            )
        bill = serializer.save(owner=request.user, transaction=tx)
        notify(
            request.user,
            "Bill payment scheduled" if is_future else "Bill paid",
            f"Your {bill.category} payment of ₹{amount:,.2f} is {('scheduled' if is_future else 'complete')}.",
            "bill",
        )
        audit(request, "bill.scheduled" if is_future else "bill.paid", bill)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        bill = self.get_object()
        if bill.transaction.status != "pending":
            return Response(
                {"detail": "Only a scheduled pending payment can be cancelled."},
                status=400,
            )
        bill.transaction.status = "failed"
        bill.transaction.description += " · Cancelled by customer"
        bill.transaction.save(update_fields=["status", "description"])
        audit(request, "bill.schedule_cancelled", bill)
        return Response(self.get_serializer(bill).data)


class LoanViewSet(viewsets.ModelViewSet):
    serializer_class = LoanSerializer
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return LoanApplication.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)
        audit(self.request, "loan.applied", serializer.instance)


class DepositViewSet(viewsets.ModelViewSet):
    serializer_class = DepositSerializer
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        return DepositProduct.objects.filter(owner=self.request.user).select_related(
            "source_account"
        )

    @transaction.atomic
    def perform_create(self, serializer):
        data = serializer.validated_data
        account_id = data.pop("account_id")
        try:
            account = BankAccount.objects.select_for_update().get(
                id=account_id, owner=self.request.user, status="active"
            )
        except BankAccount.DoesNotExist:
            from rest_framework.exceptions import ValidationError

            raise ValidationError({"account_id": "Choose one of your active accounts."})
        amount = data["principal"]
        if account.balance < amount:
            from rest_framework.exceptions import ValidationError

            raise ValidationError({"principal": "Insufficient available balance."})
        if account.balance - amount < account.minimum_balance:
            from rest_framework.exceptions import ValidationError

            raise ValidationError(
                {
                    "principal": "This deposit would take the account below its minimum balance."
                }
            )
        account.balance -= amount
        account.save(update_fields=["balance"])
        months = data["tenure_months"]
        due = timezone.localdate() + timedelta(days=30 * months)
        product = serializer.save(
            owner=self.request.user, source_account=account, maturity_date=due
        )
        tx = Transaction.objects.create(
            sender=account,
            initiated_by=self.request.user,
            kind="withdrawal",
            amount=amount,
            description=f"{product.product_type.title()} opened",
        )
        TransactionLedger.objects.create(
            transaction=tx,
            account=account,
            direction="debit",
            amount=amount,
            balance_after=account.balance,
        )
        notify(
            self.request.user,
            "Deposit opened",
            f"Your {product.get_product_type_display()} has been opened.",
            "deposit",
        )
        audit(self.request, "deposit.opened", product)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        product = self.get_object()
        if product.status != "active":
            return Response(
                {"detail": "This deposit has already been closed."}, status=400
            )
        account = BankAccount.objects.select_for_update().get(
            pk=product.source_account_id
        )
        account.balance += product.principal
        account.save(update_fields=["balance"])
        product.status = "closed"
        product.save(update_fields=["status"])
        tx = Transaction.objects.create(
            receiver=account,
            initiated_by=request.user,
            kind="deposit",
            amount=product.principal,
            description="Simulated premature deposit closure with no accrued interest",
        )
        TransactionLedger.objects.create(
            transaction=tx,
            account=account,
            direction="credit",
            amount=product.principal,
            balance_after=account.balance,
        )
        audit(request, "deposit.closed", product)
        return Response(status=204)


class CardViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = CardSerializer

    def get_queryset(self):
        return BankCard.objects.filter(owner=self.request.user).select_related(
            "account"
        )

    @action(detail=False, methods=["post"])
    def request_card(self, request):
        try:
            account = BankAccount.objects.get(
                id=request.data.get("account_id"), owner=request.user, status="active"
            )
        except BankAccount.DoesNotExist:
            return Response(
                {"detail": "Choose one of your active accounts."}, status=400
            )
        card = BankCard.objects.create(
            owner=request.user,
            account=account,
            last_four=f"{secrets.randbelow(10000):04d}",
            expiry_month=timezone.localdate().month,
            expiry_year=timezone.localdate().year + 3,
        )
        audit(request, "card.issued", card)
        return Response(
            CardSerializer(card, context={"request": request}).data, status=201
        )

    @action(detail=True, methods=["post"])
    def toggle(self, request, pk=None):
        card = self.get_object()
        card.status = "blocked" if card.status == "active" else "active"
        card.save(update_fields=["status"])
        audit(request, "card.status_changed", card)
        return Response(self.get_serializer(card).data)

    @action(detail=True, methods=["post"])
    def replacement(self, request, pk=None):
        old = self.get_object()
        old.status = "replaced"
        old.save(update_fields=["status"])
        card = BankCard.objects.create(
            owner=request.user,
            account=old.account,
            last_four=f"{secrets.randbelow(10000):04d}",
            expiry_month=timezone.localdate().month,
            expiry_year=timezone.localdate().year + 3,
            daily_limit=old.daily_limit,
        )
        audit(request, "card.replacement_requested", card)
        return Response(self.get_serializer(card).data, status=201)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def set_limit(self, request, pk=None):
        card = self.get_object()
        try:
            limit = Decimal(str(request.data.get("daily_limit", "")))
        except InvalidOperation:
            return Response({"detail": "Enter a valid limit."}, status=400)
        if limit < Decimal("1000") or limit > Decimal("200000"):
            return Response(
                {"detail": "Choose a demo limit between ₹1,000 and ₹2,00,000."},
                status=400,
            )
        pin_error = verify_transaction_pin(
            request.user, request.data.get("transaction_pin")
        )
        if pin_error:
            return pin_error
        card.daily_limit = limit
        card.save(update_fields=["daily_limit"])
        audit(request, "card.limit_changed", card, {"daily_limit": str(limit)})
        return Response(self.get_serializer(card).data)


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = NotificationSerializer

    def get_queryset(self):
        return Notification.objects.filter(owner=self.request.user)

    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        item = self.get_object()
        item.is_read = True
        item.save(update_fields=["is_read"])
        return Response(self.get_serializer(item).data)

    @action(detail=False, methods=["post"])
    def read_all(self, request):
        self.get_queryset().filter(is_read=False).update(is_read=True)
        return Response({"updated": True})


class DashboardView(APIView):
    def get(self, request):
        accounts = BankAccount.objects.filter(owner=request.user, status="active")
        now = timezone.now()
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        txs = Transaction.objects.filter(
            Q(sender__owner=request.user) | Q(receiver__owner=request.user),
            created_at__gte=start,
            status="completed",
        ).distinct()
        monthly_income = txs.filter(receiver__owner=request.user).exclude(
            kind="transfer", sender__owner=request.user
        ).aggregate(v=Sum("amount"))["v"] or Decimal("0")
        monthly_expenses = txs.filter(sender__owner=request.user).exclude(
            kind="transfer", receiver__owner=request.user
        ).aggregate(v=Sum("amount"))["v"] or Decimal("0")
        owned = Transaction.objects.filter(
            Q(sender__owner=request.user) | Q(receiver__owner=request.user)
        ).distinct()
        completed = owned.filter(status="completed")
        totals = {
            "total_deposits": completed.filter(
                kind="deposit", receiver__owner=request.user
            ).aggregate(v=Sum("amount"))["v"]
            or Decimal("0"),
            "total_withdrawals": completed.filter(
                kind="withdrawal", sender__owner=request.user
            ).aggregate(v=Sum("amount"))["v"]
            or Decimal("0"),
            "total_transfers_sent": completed.filter(
                kind="transfer", sender__owner=request.user
            )
            .exclude(receiver__owner=request.user)
            .aggregate(v=Sum("amount"))["v"]
            or Decimal("0"),
            "total_transfers_received": completed.filter(
                kind="transfer", receiver__owner=request.user
            )
            .exclude(sender__owner=request.user)
            .aggregate(v=Sum("amount"))["v"]
            or Decimal("0"),
        }
        monthly_totals = {
            "monthly_deposits": txs.filter(
                status="completed", kind="deposit", receiver__owner=request.user
            ).aggregate(v=Sum("amount"))["v"]
            or Decimal("0"),
            "monthly_withdrawals": txs.filter(
                status="completed", kind="withdrawal", sender__owner=request.user
            ).aggregate(v=Sum("amount"))["v"]
            or Decimal("0"),
            "monthly_transfers_sent": txs.filter(
                status="completed", kind="transfer", sender__owner=request.user
            )
            .exclude(receiver__owner=request.user)
            .aggregate(v=Sum("amount"))["v"]
            or Decimal("0"),
        }
        today = timezone.localdate()
        week_start = today - timedelta(days=6)
        grouped_cashflow = (
            TransactionLedger.objects.filter(
                account__owner=request.user,
                transaction__status="completed",
                transaction__created_at__date__gte=week_start,
                transaction__created_at__date__lte=today,
            )
            .annotate(day=TruncDate("transaction__created_at"))
            .values("day", "direction")
            .annotate(amount=Sum("amount"))
        )
        cashflow_by_day = {}
        for row in grouped_cashflow:
            entry = cashflow_by_day.setdefault(
                row["day"], {"incoming": Decimal("0"), "outgoing": Decimal("0")}
            )
            entry["incoming" if row["direction"] == "credit" else "outgoing"] = row[
                "amount"
            ]
        weekly_cashflow = [
            {
                "date": week_start + timedelta(days=offset),
                "incoming": cashflow_by_day.get(
                    week_start + timedelta(days=offset), {}
                ).get("incoming", Decimal("0")),
                "outgoing": cashflow_by_day.get(
                    week_start + timedelta(days=offset), {}
                ).get("outgoing", Decimal("0")),
            }
            for offset in range(7)
        ]
        recent = (
            Transaction.objects.filter(
                Q(sender__owner=request.user) | Q(receiver__owner=request.user)
            )
            .distinct()
            .order_by("-created_at")[:6]
        )
        return Response(
            {
                "customer_name": request.user.get_full_name() or request.user.email,
                "total_balance": sum((a.balance for a in accounts), Decimal("0")),
                "savings_balance": accounts.filter(account_type="savings").aggregate(
                    v=Sum("balance")
                )["v"]
                or Decimal("0"),
                "current_balance": accounts.filter(account_type="current").aggregate(
                    v=Sum("balance")
                )["v"]
                or Decimal("0"),
                "monthly_income": monthly_income,
                "monthly_expenses": monthly_expenses,
                "customer_id": request.user.pk,
                **totals,
                **monthly_totals,
                "weekly_cashflow": weekly_cashflow,
                "accounts": AccountSerializer(accounts, many=True).data,
                "recent_transactions": TransactionSerializer(
                    recent, many=True, context={"request": request}
                ).data,
                "unread_notifications": request.user.notifications.filter(
                    is_read=False
                ).count(),
                "account_status": (
                    "Active" if accounts.exists() else "No active accounts"
                ),
            }
        )


class StatementView(APIView):
    def get(self, request):
        p = request.query_params
        start_date = parse_date(p.get("from", "")) if p.get("from") else None
        end_date = parse_date(p.get("to", "")) if p.get("to") else None
        if p.get("from") and not start_date:
            raise ValidationError({"from": "Enter a valid date (YYYY-MM-DD)."})
        if p.get("to") and not end_date:
            raise ValidationError({"to": "Enter a valid date (YYYY-MM-DD)."})
        if start_date and end_date and start_date > end_date:
            raise ValidationError({"to": "End date must not precede start date."})

        accounts = BankAccount.objects.filter(owner=request.user)
        if p.get("account_id"):
            try:
                account_id = int(p["account_id"])
            except (TypeError, ValueError):
                raise ValidationError({"account_id": "Choose a valid account."})
            account = accounts.filter(pk=account_id).first()
            if not account:
                raise NotFound("Account not found.")
            accounts = accounts.filter(pk=account.pk)

        ledger = TransactionLedger.objects.filter(
            account__in=accounts, transaction__status="completed"
        )

        def ledger_net(entries):
            totals = entries.aggregate(
                credits=Sum("amount", filter=Q(direction="credit")),
                debits=Sum("amount", filter=Q(direction="debit")),
            )
            return (totals["credits"] or Decimal("0")) - (
                totals["debits"] or Decimal("0")
            )

        current_balance = sum(accounts.values_list("balance", flat=True), Decimal("0"))
        full_net = ledger_net(ledger)
        opening_entries = (
            ledger.filter(transaction__created_at__date__lt=start_date)
            if start_date
            else ledger.none()
        )
        opening_balance = current_balance - full_net + ledger_net(opening_entries)
        period_entries = ledger
        if start_date:
            period_entries = period_entries.filter(
                transaction__created_at__date__gte=start_date
            )
        if end_date:
            period_entries = period_entries.filter(
                transaction__created_at__date__lte=end_date
            )
        closing_balance = opening_balance + ledger_net(period_entries)

        tx_filter = Q(sender__owner=request.user) | Q(receiver__owner=request.user)
        if p.get("account_id"):
            tx_filter = Q(sender_id=account.pk) | Q(receiver_id=account.pk)
        qs = (
            Transaction.objects.filter(tx_filter)
            .select_related("sender", "receiver")
            .distinct()
            .order_by("created_at")
        )
        if start_date:
            qs = qs.filter(created_at__date__gte=start_date)
        if end_date:
            qs = qs.filter(created_at__date__lte=end_date)
        if request.query_params.get("output") == "pdf":
            from reportlab.lib.pagesizes import A4
            from reportlab.pdfgen import canvas

            output = BytesIO()
            pdf = canvas.Canvas(output, pagesize=A4)
            width, height = A4
            y = height - 52
            pdf.setTitle("BankPro Demo Statement")
            pdf.setFont("Helvetica-Bold", 18)
            pdf.drawString(42, y, "BankPro · Demo account statement")
            y -= 22
            pdf.setFont("Helvetica", 9)
            pdf.drawString(
                42, y, f"Customer: {request.user.get_full_name() or request.user.email}"
            )
            y -= 14
            pdf.drawString(
                42, y, "Simulated activity only · No real funds or payment processing"
            )
            y -= 15
            period_label = f"Period: {start_date or 'All time'} to {end_date or timezone.localdate()}"
            pdf.drawString(42, y, period_label)
            y -= 13
            pdf.drawString(42, y, f"Opening balance: INR {opening_balance:,.2f}")
            y -= 13
            pdf.drawString(42, y, f"Closing balance: INR {closing_balance:,.2f}")
            y -= 24
            pdf.setFont("Helvetica-Bold", 8)
            pdf.drawString(42, y, "DATE / REFERENCE")
            pdf.drawString(195, y, "TYPE / DESCRIPTION")
            pdf.drawRightString(width - 42, y, "AMOUNT (INR)")
            y -= 10
            pdf.line(42, y, width - 42, y)
            y -= 13
            pdf.setFont("Helvetica", 7.5)
            for item in qs:
                if y < 55:
                    pdf.showPage()
                    y = height - 50
                    pdf.setFont("Helvetica", 7.5)
                pdf.drawString(
                    42, y, item.created_at.strftime("%d %b %Y") + " · " + item.reference
                )
                pdf.drawString(
                    195,
                    y,
                    (item.kind.replace("_", " ").title() + " · " + item.description)[
                        :55
                    ],
                )
                pdf.drawRightString(width - 42, y, f"{item.amount:,.2f}")
                y -= 14
            pdf.setFont("Helvetica-Oblique", 7)
            pdf.drawString(
                42,
                32,
                "This document is generated by a local demonstration application and is not a bank statement.",
            )
            pdf.save()
            response = HttpResponse(output.getvalue(), content_type="application/pdf")
            response["Content-Disposition"] = (
                'attachment; filename="bankpro-demo-statement.pdf"'
            )
            return response
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="bankpro-statement.csv"'
        w = csv.writer(response)
        w.writerow(
            [
                "Reference",
                "Date",
                "Type",
                "Status",
                "Debit account ending",
                "Credit account ending",
                "Amount",
                "Description",
            ]
        )
        w.writerow(
            [
                "",
                start_date or "",
                "balance",
                "",
                "",
                "",
                opening_balance,
                "Opening balance",
            ]
        )
        for x in qs:
            w.writerow(
                [
                    x.reference,
                    x.created_at.isoformat(),
                    x.kind,
                    x.status,
                    x.sender.account_number[-4:] if x.sender else "",
                    x.receiver.account_number[-4:] if x.receiver else "",
                    x.amount,
                    x.description,
                ]
            )
        w.writerow(
            [
                "",
                end_date or timezone.localdate(),
                "balance",
                "",
                "",
                "",
                closing_balance,
                "Closing balance",
            ]
        )
        return response


class AdminOverviewView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response(
            {
                "customers": User.objects.filter(
                    is_staff=False, is_superuser=False
                ).count(),
                "accounts": BankAccount.objects.count(),
                "active_accounts": BankAccount.objects.filter(status="active").count(),
                "deposits": Transaction.objects.filter(
                    kind="deposit", status="completed"
                ).aggregate(v=Sum("amount"))["v"]
                or 0,
                "withdrawals": Transaction.objects.filter(
                    kind="withdrawal", status="completed"
                ).aggregate(v=Sum("amount"))["v"]
                or 0,
                "transactions": Transaction.objects.count(),
                "transfers": Transaction.objects.filter(
                    kind="transfer", status="completed"
                ).count(),
                "transaction_volume": Transaction.objects.filter(
                    status="completed"
                ).aggregate(v=Sum("amount"))["v"]
                or 0,
                "pending_loans": LoanApplication.objects.filter(
                    status="pending"
                ).count(),
                "loan_applications": LoanApplication.objects.count(),
            }
        )
