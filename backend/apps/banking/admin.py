from django.contrib import admin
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
)


@admin.register(CustomerProfile)
class CustomerProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "phone", "email_verified")
    search_fields = ("user__email", "user__first_name", "user__last_name", "phone")
    readonly_fields = ("created_at",)
    exclude = ("transaction_pin", "pin_failed_attempts", "pin_locked_until")


@admin.register(BankAccount)
class BankAccountAdmin(admin.ModelAdmin):
    list_display = (
        "account_number",
        "owner",
        "account_type",
        "balance",
        "status",
        "created_at",
    )
    list_filter = ("account_type", "status")
    search_fields = ("account_number", "owner__email")
    readonly_fields = ("account_number", "balance", "ifsc", "created_at")
    actions = ("activate_accounts", "freeze_accounts")

    @admin.action(description="Activate selected demo accounts")
    def activate_accounts(self, request, queryset):
        rows = list(queryset)
        queryset.update(status="active")
        AuditLog.objects.bulk_create(
            [
                AuditLog(
                    actor=request.user,
                    action="admin.account_activated",
                    object_type="BankAccount",
                    object_id=str(x.pk),
                )
                for x in rows
            ]
        )

    @admin.action(description="Freeze selected demo accounts")
    def freeze_accounts(self, request, queryset):
        rows = list(queryset)
        queryset.update(status="frozen")
        AuditLog.objects.bulk_create(
            [
                AuditLog(
                    actor=request.user,
                    action="admin.account_frozen",
                    object_type="BankAccount",
                    object_id=str(x.pk),
                )
                for x in rows
            ]
        )


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = (
        "reference",
        "kind",
        "amount",
        "status",
        "initiated_by",
        "created_at",
    )
    list_filter = ("kind", "status", "channel")
    search_fields = ("reference", "initiated_by__email", "description")
    readonly_fields = tuple(f.name for f in Transaction._meta.fields)


@admin.register(LoanApplication)
class LoanApplicationAdmin(admin.ModelAdmin):
    list_display = (
        "owner",
        "loan_type",
        "amount",
        "tenure_months",
        "status",
        "created_at",
    )
    list_filter = ("loan_type", "status")
    search_fields = ("owner__email",)
    actions = ("approve_selected", "reject_selected")

    @admin.action(description="Approve selected demo applications")
    def approve_selected(self, request, queryset):
        rows = list(queryset)
        queryset.update(status="approved")
        AuditLog.objects.bulk_create(
            [
                AuditLog(
                    actor=request.user,
                    action="admin.loan_approved",
                    object_type="LoanApplication",
                    object_id=str(x.pk),
                )
                for x in rows
            ]
        )

    @admin.action(description="Reject selected demo applications")
    def reject_selected(self, request, queryset):
        rows = list(queryset)
        queryset.update(status="rejected")
        AuditLog.objects.bulk_create(
            [
                AuditLog(
                    actor=request.user,
                    action="admin.loan_rejected",
                    object_type="LoanApplication",
                    object_id=str(x.pk),
                )
                for x in rows
            ]
        )


@admin.register(Beneficiary)
class BeneficiaryAdmin(admin.ModelAdmin):
    list_display = ("owner", "account", "nickname", "created_at")
    search_fields = ("owner__email", "account__account_number")


@admin.register(BillPayment)
class BillPaymentAdmin(admin.ModelAdmin):
    list_display = ("owner", "category", "consumer_number", "transaction", "created_at")
    list_filter = ("category",)


@admin.register(DepositProduct)
class DepositProductAdmin(admin.ModelAdmin):
    list_display = (
        "owner",
        "product_type",
        "principal",
        "annual_rate",
        "tenure_months",
        "status",
        "maturity_date",
    )
    list_filter = ("product_type", "status")


@admin.register(BankCard)
class BankCardAdmin(admin.ModelAdmin):
    list_display = ("owner", "account", "masked_number", "status", "daily_limit")
    readonly_fields = ("last_four",)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("owner", "title", "category", "is_read", "created_at")
    list_filter = ("category", "is_read")


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = (
        "actor",
        "action",
        "object_type",
        "object_id",
        "ip_address",
        "created_at",
    )
    readonly_fields = tuple(f.name for f in AuditLog._meta.fields)


@admin.register(EmailVerification)
class EmailVerificationAdmin(admin.ModelAdmin):
    list_display = ("owner", "expires_at", "created_at")
    readonly_fields = ("token", "expires_at", "created_at")


@admin.register(TransactionLedger)
class TransactionLedgerAdmin(admin.ModelAdmin):
    list_display = (
        "transaction",
        "account",
        "direction",
        "amount",
        "balance_after",
        "created_at",
    )
    readonly_fields = tuple(f.name for f in TransactionLedger._meta.fields)
