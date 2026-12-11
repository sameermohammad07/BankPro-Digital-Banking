from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from apps.banking.models import (
    BankAccount,
    BankCard,
    Beneficiary,
    CustomerProfile,
    Notification,
)

User = get_user_model()


class Command(BaseCommand):
    help = "Create any missing local BankPro demo customers and admin account."

    CUSTOMERS = (
        {
            "name": "Demo Customer One",
            "email": "customer1@demobank.test",
            "account_number": "100000000001",
            "balance": Decimal("10000.00"),
        },
        {
            "name": "Demo Customer Two",
            "email": "customer2@demobank.test",
            "account_number": "100000000002",
            "balance": Decimal("5000.00"),
        },
    )

    def handle(self, *args, **options):
        accounts = []
        for customer in self.CUSTOMERS:
            first_name, last_name = customer["name"].rsplit(" ", 1)
            user, user_created = User.objects.get_or_create(
                username=customer["email"],
                defaults={
                    "email": customer["email"],
                    "first_name": first_name,
                    "last_name": last_name,
                },
            )
            if user_created:
                user.set_password("Demo@123")
                user.save(update_fields=["password"])

            profile, profile_created = CustomerProfile.objects.get_or_create(
                user=user, defaults={"email_verified": True}
            )
            if profile_created or not profile.transaction_pin:
                profile.set_pin("123456")
                profile.save(update_fields=["transaction_pin"])

            account, _ = BankAccount.objects.get_or_create(
                owner=user,
                account_type=BankAccount.Type.SAVINGS,
                defaults={
                    "account_number": customer["account_number"],
                    "balance": customer["balance"],
                    "ifsc": "BPRO0000123",
                },
            )
            accounts.append((user, account))
            BankCard.objects.get_or_create(
                owner=user,
                account=account,
                defaults={"last_four": "2048", "expiry_month": 12, "expiry_year": 2029},
            )

        (customer_a, account_a), (customer_b, account_b) = accounts
        Beneficiary.objects.get_or_create(
            owner=customer_a,
            account=account_b,
            defaults={"nickname": "Demo Customer Two"},
        )
        Beneficiary.objects.get_or_create(
            owner=customer_b,
            account=account_a,
            defaults={"nickname": "Demo Customer One"},
        )

        admin, admin_created = User.objects.get_or_create(
            username="admin@demobank.test",
            defaults={
                "email": "admin@demobank.test",
                "first_name": "Demo",
                "last_name": "Admin",
                "is_staff": True,
                "is_superuser": True,
            },
        )
        if admin_created:
            admin.set_password("Admin@123")
            admin.save(update_fields=["password"])

        for user, _account in accounts:
            Notification.objects.get_or_create(
                owner=user,
                title="Welcome to BankPro",
                defaults={
                    "message": "Your demo account is ready. Banking actions are simulated.",
                    "category": "account",
                },
            )

        self.stdout.write(
            self.style.SUCCESS(
                "Demo accounts ready: customer1@demobank.test and "
                "customer2@demobank.test (password Demo@123, transaction PIN 123456)."
            )
        )
        self.stdout.write("Demo admin ready: admin@demobank.test / Admin@123")
