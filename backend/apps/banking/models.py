import secrets
import uuid
import bcrypt
from decimal import Decimal
from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


def account_number():
    return "91" + "".join(secrets.choice("0123456789") for _ in range(12))


def reference_number():
    return "BP" + timezone.now().strftime("%y%m%d") + secrets.token_hex(4).upper()


class CustomerProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    phone = models.CharField(max_length=20, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    address = models.TextField(blank=True)
    gender = models.CharField(max_length=30, blank=True)
    pan_number = models.CharField(max_length=10, blank=True)
    transaction_pin = models.CharField(max_length=128, blank=True)
    pin_failed_attempts = models.PositiveSmallIntegerField(default=0)
    pin_locked_until = models.DateTimeField(null=True, blank=True)
    email_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def set_pin(self, pin):
        self.transaction_pin = make_password(str(pin))

    def check_pin(self, pin):
        candidate = str(pin or "")
        if not candidate.isascii() or not candidate.isdigit() or len(candidate) != 6:
            return False
        stored = self.transaction_pin
        if stored.startswith(("$2a$", "$2b$", "$2y$")):
            try:
                if not bcrypt.checkpw(
                    candidate.encode("utf-8"), stored.encode("ascii")
                ):
                    return False
                self.set_pin(candidate)
                self.save(update_fields=["transaction_pin"])
                return True
            except (ValueError, TypeError):
                return False
        return bool(stored and check_password(candidate, stored))

    def __str__(self):
        return self.user.get_full_name() or self.user.email


class EmailVerification(models.Model):
    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="email_verification",
    )
    token = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)


class PinResetToken(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="pin_reset_token",
    )
    token_hash = models.CharField(max_length=128)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)


class BankAccount(models.Model):
    class Type(models.TextChoices):
        SAVINGS = "savings", "Savings"
        CURRENT = "current", "Current"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        FROZEN = "frozen", "Frozen"
        CLOSED = "closed", "Closed"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bank_accounts"
    )
    account_number = models.CharField(
        max_length=14, unique=True, default=account_number, db_index=True
    )
    account_type = models.CharField(
        max_length=10, choices=Type.choices, default=Type.SAVINGS
    )
    balance = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(Decimal("0"))],
    )
    minimum_balance = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(Decimal("0"))],
    )
    ifsc = models.CharField(max_length=11, default="BPRO0000123")
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.ACTIVE
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["owner", "status"])]

    def __str__(self):
        return f"{self.account_type} •••• {self.account_number[-4:]}"


class Beneficiary(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="beneficiaries"
    )
    account = models.ForeignKey(
        BankAccount, on_delete=models.CASCADE, related_name="saved_by"
    )
    nickname = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "account"], name="unique_saved_beneficiary"
            )
        ]


class Transaction(models.Model):
    class Kind(models.TextChoices):
        DEPOSIT = "deposit", "Deposit"
        WITHDRAWAL = "withdrawal", "Withdrawal"
        TRANSFER = "transfer", "Transfer"
        BILL = "bill_payment", "Bill payment"

    class Status(models.TextChoices):
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        PENDING = "pending", "Pending"

    reference = models.CharField(
        max_length=20, unique=True, default=reference_number, db_index=True
    )
    idempotency_key = models.UUIDField(null=True, blank=True)
    sender = models.ForeignKey(
        BankAccount,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="outgoing_transactions",
    )
    receiver = models.ForeignKey(
        BankAccount,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="incoming_transactions",
    )
    initiated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="transactions"
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    amount = models.DecimalField(
        max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.COMPLETED
    )
    description = models.CharField(max_length=180, blank=True)
    channel = models.CharField(max_length=20, default="simulated")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["initiated_by", "created_at"]),
            models.Index(fields=["kind", "status"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["initiated_by", "idempotency_key"],
                condition=models.Q(idempotency_key__isnull=False),
                name="unique_user_idempotency_key",
            )
        ]


class TransactionLedger(models.Model):
    class Direction(models.TextChoices):
        CREDIT = "credit", "Credit"
        DEBIT = "debit", "Debit"

    transaction = models.ForeignKey(
        Transaction, on_delete=models.PROTECT, related_name="ledger_entries"
    )
    account = models.ForeignKey(
        BankAccount, on_delete=models.PROTECT, related_name="ledger_entries"
    )
    direction = models.CharField(max_length=6, choices=Direction.choices)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    balance_after = models.DecimalField(max_digits=14, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)


class BillPayment(models.Model):
    CATEGORIES = [
        (x, x.replace("_", " ").title())
        for x in [
            "electricity",
            "water",
            "mobile",
            "broadband",
            "gas",
            "dth",
            "credit_card",
        ]
    ]
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bill_payments"
    )
    transaction = models.OneToOneField(
        Transaction, on_delete=models.PROTECT, related_name="bill"
    )
    category = models.CharField(max_length=20, choices=CATEGORIES)
    consumer_number = models.CharField(max_length=80)
    scheduled_for = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def amount(self):
        return self.transaction.amount


class LoanApplication(models.Model):
    TYPES = [
        (x, x.replace("_", " ").title())
        for x in ["personal", "home", "education", "vehicle"]
    ]
    STATUSES = [
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    ]
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="loan_applications",
    )
    loan_type = models.CharField(max_length=16, choices=TYPES)
    amount = models.DecimalField(
        max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal("1"))]
    )
    annual_rate = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("10.50")
    )
    tenure_months = models.PositiveSmallIntegerField(default=36)
    status = models.CharField(max_length=12, choices=STATUSES, default="pending")
    created_at = models.DateTimeField(auto_now_add=True)


class DepositProduct(models.Model):
    class Type(models.TextChoices):
        FIXED = "fixed", "Fixed deposit"
        RECURRING = "recurring", "Recurring deposit"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="deposit_products",
    )
    source_account = models.ForeignKey(
        BankAccount, on_delete=models.PROTECT, related_name="funded_deposits"
    )
    product_type = models.CharField(max_length=10, choices=Type.choices)
    principal = models.DecimalField(
        max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal("1"))]
    )
    annual_rate = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("6.50")
    )
    tenure_months = models.PositiveSmallIntegerField(default=12)
    opened_at = models.DateTimeField(auto_now_add=True)
    maturity_date = models.DateField()
    status = models.CharField(max_length=12, default="active")


class BankCard(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bank_cards"
    )
    account = models.ForeignKey(
        BankAccount, on_delete=models.CASCADE, related_name="cards"
    )
    last_four = models.CharField(max_length=4)
    expiry_month = models.PositiveSmallIntegerField()
    expiry_year = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=10, default="active")
    daily_limit = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("50000.00")
    )
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def masked_number(self):
        return f"•••• •••• •••• {self.last_four}"


class Notification(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    title = models.CharField(max_length=100)
    message = models.CharField(max_length=280)
    category = models.CharField(max_length=24, default="account")
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)


class AuditLog(models.Model):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.SET_NULL,
        related_name="audit_events",
    )
    action = models.CharField(max_length=80)
    object_type = models.CharField(max_length=60, blank=True)
    object_id = models.CharField(max_length=60, blank=True)
    detail = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
