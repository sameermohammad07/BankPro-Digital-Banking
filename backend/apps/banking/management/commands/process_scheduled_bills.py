from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from apps.banking.models import (
    BillPayment,
    BankAccount,
    TransactionLedger,
    Notification,
)


class Command(BaseCommand):
    help = "Process due simulated bill payments once per day (safe to run repeatedly)."

    def handle(self, *args, **options):
        due = BillPayment.objects.filter(
            scheduled_for__lte=timezone.localdate(), transaction__status="pending"
        ).select_related("transaction")
        processed = failed = 0
        for bill_id in due.values_list("id", flat=True):
            with transaction.atomic():
                bill = (
                    BillPayment.objects.select_for_update()
                    .select_related("owner", "transaction")
                    .get(pk=bill_id)
                )
                if bill.transaction.status != "pending":
                    continue
                account = BankAccount.objects.select_for_update().get(
                    pk=bill.transaction.sender_id
                )
                amount = bill.transaction.amount
                if (
                    account.status != "active"
                    or account.balance - amount < account.minimum_balance
                ):
                    bill.transaction.status = "failed"
                    bill.transaction.description += (
                        " · Failed: unavailable balance or account"
                    )
                    bill.transaction.save(update_fields=["status", "description"])
                    Notification.objects.create(
                        owner=bill.owner,
                        title="Scheduled bill not paid",
                        message=f"Your {bill.category} payment could not be processed due to available balance or account status.",
                        category="bill",
                    )
                    failed += 1
                    continue
                account.balance -= amount
                account.save(update_fields=["balance"])
                bill.transaction.status = "completed"
                bill.transaction.save(update_fields=["status"])
                TransactionLedger.objects.create(
                    transaction=bill.transaction,
                    account=account,
                    direction="debit",
                    amount=amount,
                    balance_after=account.balance,
                )
                Notification.objects.create(
                    owner=bill.owner,
                    title="Scheduled bill paid",
                    message=f"Your {bill.category} payment of ₹{amount:,.2f} was processed.",
                    category="bill",
                )
                processed += 1
        self.stdout.write(
            self.style.SUCCESS(
                f"Scheduled bills processed: {processed} paid, {failed} failed."
            )
        )
