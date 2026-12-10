from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone
from apps.banking.models import (
    CustomerProfile,
    BankAccount,
    Beneficiary,
    BankCard,
    Transaction,
    TransactionLedger,
    Notification,
)

User = get_user_model()


class Command(BaseCommand):
    help = (
        "Create the local BankPro demo customers, accounts, cards, and sample activity."
    )

    def handle(self, *args, **options):
        main, _ = User.objects.get_or_create(
            username="demo@bankpro.local",
            defaults={
                "email": "demo@bankpro.local",
                "first_name": "Sameer",
                "last_name": "Mohammad",
            },
        )
        main.email = "demo@bankpro.local"
        main.first_name = "Sameer"
        main.last_name = "Mohammad"
        main.set_password("DemoBank!2026")
        main.save()
        profile, _ = CustomerProfile.objects.get_or_create(
            user=main,
            defaults={
                "phone": "+91 90000 12345",
                "address": "Hyderabad, Telangana",
                "email_verified": True,
            },
        )
        profile.set_pin("246810")
        profile.email_verified = True
        profile.save()
        savings, _ = BankAccount.objects.get_or_create(
            owner=main,
            account_type="savings",
            defaults={"balance": Decimal("128450.75")},
        )
        current, _ = BankAccount.objects.get_or_create(
            owner=main,
            account_type="current",
            defaults={"balance": Decimal("42750.00")},
        )
        other, _ = User.objects.get_or_create(
            username="friend@bankpro.local",
            defaults={
                "email": "friend@bankpro.local",
                "first_name": "Aarav",
                "last_name": "Kumar",
            },
        )
        other.set_password("DemoBank!2026")
        other.save()
        other_profile, _ = CustomerProfile.objects.get_or_create(
            user=other,
            defaults={
                "phone": "+91 90000 54321",
                "address": "Hyderabad",
                "email_verified": True,
            },
        )
        other_profile.set_pin("135790")
        other_profile.email_verified = True
        other_profile.save()
        friend, _ = BankAccount.objects.get_or_create(
            owner=other,
            account_type="savings",
            defaults={"balance": Decimal("68000.00")},
        )
        Beneficiary.objects.get_or_create(
            owner=main, account=friend, defaults={"nickname": "Aarav"}
        )
        Beneficiary.objects.get_or_create(
            owner=other, account=savings, defaults={"nickname": "Sameer"}
        )
        BankCard.objects.get_or_create(
            owner=main,
            account=savings,
            defaults={"last_four": "2048", "expiry_month": 12, "expiry_year": 2029},
        )
        for ref, kind, amount, desc, receiver in [
            ("BPDEMO001", "deposit", Decimal("25000.00"), "Monthly stipend", savings),
            (
                "BPDEMO002",
                "bill_payment",
                Decimal("1840.00"),
                "Electricity bill payment",
                None,
            ),
            ("BPDEMO003", "transfer", Decimal("3500.00"), "Rent contribution", None),
        ]:
            sender = current if kind != "deposit" else None
            tx, _ = Transaction.objects.get_or_create(
                reference=ref,
                defaults={
                    "sender": sender,
                    "receiver": receiver,
                    "initiated_by": main,
                    "kind": kind,
                    "amount": amount,
                    "description": desc,
                    "created_at": timezone.now() - timezone.timedelta(days=len(ref)),
                },
            )
            for account, direction in (
                [(receiver, "credit")] if kind == "deposit" else [(sender, "debit")]
            ):
                TransactionLedger.objects.get_or_create(
                    transaction=tx,
                    account=account,
                    direction=direction,
                    defaults={"amount": amount, "balance_after": account.balance},
                )
        Notification.objects.get_or_create(
            owner=main,
            title="Welcome to BankPro",
            defaults={
                "message": "Your simulated digital banking demo is ready to explore.",
                "category": "account",
            },
        )
        self.stdout.write(
            self.style.SUCCESS(
                "Demo ready: demo@bankpro.local / DemoBank!2026 (transaction PIN 246810)."
            )
        )
        self.stdout.write(
            "Transfer recipient: friend@bankpro.local / DemoBank!2026 (PIN 135790). Their account is already saved as a beneficiary."
        )
